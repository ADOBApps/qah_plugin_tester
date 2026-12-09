"""Headless contract checks for a QAH plugin (runs in its own process).

The runner is intentionally self-contained: it stubs the QAH host modules,
imports the plugin, builds its widget offscreen and writes one JSON file. The
caller only reads the JSON, so a segfault or a hang cannot take down the
tester.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time
import traceback
import types
from pathlib import Path
from typing import Any, Dict, List, Optional

REQUIRED_KEYS = ("id", "name", "version", "author", "main", "type")


def _ensure_app() -> bool:
    """Plugins build QIcons in __init__; Qt needs an app before that."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PySide6.QtWidgets import QApplication
    except Exception:
        return False
    QApplication.instance() or QApplication([])
    return True


def _check(name: str, status: str, detail: str = "",
           duration_ms: float = 0.0) -> Dict[str, Any]:
    return {"name": name, "status": status, "detail": detail,
            "duration_ms": round(duration_ms, 1)}


def _timed(name: str, function, *args):
    started = time.perf_counter()
    try:
        status, detail = function(*args)
    except Exception as exc:
        status = "error"
        detail = f"{type(exc).__name__}: {exc}"
    return _check(name, status, detail, (time.perf_counter() - started) * 1000)


# ---------------------------------------------------------------------------
# Host stubs
# ---------------------------------------------------------------------------

def _stub_host() -> None:
    if "plugins.libs.plugin_manager" in sys.modules:
        return

    class PluginInfo:  # minimal stand-in for the host object
        name = "test"
        version = "0.0.0"
        author = "test"
        description = ""
        category = "test"
        main_file = "__init__.py"
        dependencies: List[str] = []
        config: Dict[str, Any] = {}
        icon = None

        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    plugins = types.ModuleType("plugins")
    plugins.__path__ = []          # type: ignore[attr-defined]
    libs = types.ModuleType("plugins.libs")
    libs.__path__ = []             # type: ignore[attr-defined]
    manager = types.ModuleType("plugins.libs.plugin_manager")
    manager.PluginInfo = PluginInfo
    base = types.ModuleType("plugins.libs.base_plugin")
    for name, module in (("plugins", plugins), ("plugins.libs", libs),
                         ("plugins.libs.plugin_manager", manager),
                         ("plugins.libs.base_plugin", base)):
        sys.modules[name] = module


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_manifest(plugin_dir: Path, manifest: Optional[Dict[str, Any]] = None):
    path = plugin_dir / "manifest.json"
    if not path.is_file():
        return "fail", "manifest.json is missing"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return "fail", f"manifest.json is not valid JSON: {exc}"
    # the host uses manifest.get("id", folder name): id is optional
    required = [key for key in REQUIRED_KEYS if key != "id"]
    missing = [key for key in required if not manifest.get(key)]
    if missing:
        return "fail", "missing keys: " + ", ".join(missing)
    declared_id = str(manifest.get("id") or plugin_dir.name)
    if declared_id != plugin_dir.name:
        return "fail", (f"id {declared_id!r} does not match the folder "
                        f"{plugin_dir.name!r}")
    version = str(manifest.get("version", ""))
    parts = version.split(".")
    if len(parts) < 2 or not all(part.isdigit() for part in parts[:2]):
        return "fail", f"version {version!r} is not X.Y[.Z]"
    return "pass", f"{declared_id} {version}"


def check_files(plugin_dir: Path, manifest: Dict[str, Any]):
    main = plugin_dir / str(manifest.get("main") or "__init__.py")
    if not main.is_file():
        return "fail", f"main file not found: {main.name}"
    icon = manifest.get("icon")
    detail = main.name
    if icon and not (plugin_dir / str(icon)).is_file():
        detail += f"; icon {icon!r} is declared but missing"
    return "pass", detail


def check_import(plugin_dir: Path, manifest: Dict[str, Any]):
    _stub_host()
    # the host inserts the plugin folder *and* its parent, in that order
    for path in (str(plugin_dir), str(plugin_dir.parent)):
        if path in sys.path:
            sys.path.remove(path)
        sys.path.insert(0, path)
    module_name = plugin_dir.name
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        return "fail", f"{type(exc).__name__}: {exc}"
    klass = getattr(module, "Plugin", None)
    if klass is None:
        candidates = [value for name, value in vars(module).items()
                      if name.endswith("Plugin") and isinstance(value, type)]
        klass = candidates[0] if candidates else None
    if klass is None:
        return "fail", "no Plugin class and no *Plugin class in the module"
    setattr(module, "__tester_plugin_class__", klass)
    return "pass", f"{module_name}.{klass.__name__}"


def check_instantiate(plugin_dir: Path, manifest: Dict[str, Any]):
    _stub_host()
    module = sys.modules.get(plugin_dir.name)
    klass = getattr(module, "__tester_plugin_class__", None) if module else None
    if klass is None:
        return "fail", "import the plugin first"
    info = types.SimpleNamespace(
        name=manifest.get("name", plugin_dir.name),
        version=manifest.get("version", "0.0.0"),
        author=manifest.get("author", ""),
        description=manifest.get("description", ""),
        category=manifest.get("category", ""),
        main_file=manifest.get("main", "__init__.py"),
        dependencies=manifest.get("dependencies", []),
        config=manifest.get("config", {}),
        icon=None,
    )
    try:
        instance = klass(info)
    except TypeError:
        instance = klass()
    setattr(instance, "__tester_info__", info)
    module.__tester_instance__ = instance
    initialize = getattr(instance, "initialize", None)
    if callable(initialize):
        value = initialize()
        if value is False:
            return "fail", "initialize() returned False"
        return "pass", f"{klass.__name__} instantiated; initialize() ok"
    return "pass", f"{klass.__name__} instantiated"


def check_menu(plugin_dir: Path, manifest: Dict[str, Any]):
    module = sys.modules.get(plugin_dir.name)
    instance = getattr(module, "__tester_instance__", None) if module else None
    if instance is None:
        return "skip", "not instantiated"
    actions = getattr(instance, "get_menu_actions", None)
    if not callable(actions):
        return "skip", "no menu actions"
    value = actions()
    if value is None:
        return "pass", "no menu actions (None)"
    return "pass", f"{len(value)} action(s)"


def check_widget(plugin_dir: Path, manifest: Dict[str, Any]):
    try:
        from PySide6.QtWidgets import QApplication, QWidget
    except Exception:
        return "skip", "PySide6 is not available"

    app = QApplication.instance() or QApplication([])
    module = sys.modules.get(plugin_dir.name)
    instance = getattr(module, "__tester_instance__", None) if module else None
    if instance is None:
        return "fail", "not instantiated"
    get_widget = getattr(instance, "get_widget", None)
    if not callable(get_widget):
        return "fail", "no get_widget() method"
    try:
        widget = get_widget()
    except Exception as exc:
        return "fail", f"{type(exc).__name__}: {exc}"
    app.processEvents()
    if widget is None:
        # a menu-only plugin is a legitimate QAH plugin (health guard, tools)
        actions = getattr(instance, "get_menu_actions", None)
        if callable(actions):
            try:
                value = actions() or []
            except Exception:
                value = []
            if value:
                return "pass", (f"headless: {len(value)} menu action(s), "
                                f"no widget")
        return "fail", "get_widget() returned None and there are no menu actions"
    if not isinstance(widget, QWidget):
        return "fail", f"get_widget() returned {type(widget).__name__}, not QWidget"
    hint = widget.sizeHint()
    detail = f"{type(widget).__name__} {hint.width()}x{hint.height()}"
    cleanup = getattr(instance, "cleanup", None)
    if callable(cleanup):
        cleanup()
        app.processEvents()
        detail += "; cleanup() ok"
    return "pass", detail


def check_runtime(plugin_dir: Path):
    names = ("runtime.lock.json", "runtime_forge.lock.json")
    lock = next((plugin_dir / name for name in names
                 if (plugin_dir / name).is_file()), None)
    if lock is None:
        return "skip", "no runtime declaration"
    try:
        from runtime_forge import api  # type: ignore
    except Exception:
        return "skip", f"{lock.name} present; runtime_forge is not installed"
    try:
        installed = api.available(plugin_dir.name)
    except Exception:
        installed = False
    if installed:
        return "pass", f"{lock.name}; runtime installed"
    return "pass", f"{lock.name}; declared (install it with runtime_forge ensure)"


CHECKS = (
    ("manifest", check_manifest, True),
    ("files", check_files, True),
    ("import", check_import, True),
    ("instantiate", check_instantiate, True),
    ("menu", check_menu, True),
    ("widget", check_widget, True),
    ("runtime", check_runtime, False),
)


def run_checks(plugin_dir: Path) -> List[Dict[str, Any]]:
    plugin_dir = Path(plugin_dir).resolve()
    _ensure_app()
    total = len(CHECKS)
    results: List[Dict[str, Any]] = []
    manifest: Dict[str, Any] = {}
    manifest_failed = False
    for index, (name, function, needs_manifest) in enumerate(CHECKS, 1):
        if manifest_failed:
            results.append(_check(name, "skip", "manifest failed"))
            print(f"@@done {index} {total} {name} skip", flush=True)
            continue
        print(f"@@start {index} {total} {name}", flush=True)
        if needs_manifest:
            results.append(_timed(name, function, plugin_dir, manifest))
        else:
            results.append(_timed(name, function, plugin_dir))
        status = results[-1]["status"]
        print(f"@@done {index} {total} {name} {status}", flush=True)
        if name == "manifest":
            try:
                manifest = json.loads((plugin_dir / "manifest.json").read_text())
            except Exception:
                manifest = {}
            manifest_failed = status == "fail"
    return results


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="QAH plugin contract checks")
    parser.add_argument("plugin_dir")
    parser.add_argument("--json", required=True)
    args = parser.parse_args(argv)
    plugin_dir = Path(args.plugin_dir).expanduser().resolve()
    try:
        results = run_checks(plugin_dir)
    except Exception:
        results = [_check("runner", "fail", traceback.format_exc()[-800:])]
    payload = {"plugin_dir": str(plugin_dir), "plugin": plugin_dir.name,
               "checks": results}
    Path(args.json).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    failed = [item for item in results if item["status"] in ("fail", "error")]
    print(f"{plugin_dir.name}: {len(results)} checks, {len(failed)} failed")
    for item in results:
        print(f"  [{item['status']:4s}] {item['name']}: {item['detail']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
