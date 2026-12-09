"""Run the contract checks in a separate process and turn them into JUnit."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List
from xml.sax.saxutils import escape, quoteattr

RUNNER = Path(__file__).with_name("runner.py")
DEFAULT_TIMEOUT = 180


def run(plugin_dir, *, timeout: int = DEFAULT_TIMEOUT) -> Dict[str, Any]:
    """Execute the checks for one plugin directory in a child process."""
    plugin_dir = Path(plugin_dir).expanduser().resolve()
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="qah_tester_") as tmp:
        out = Path(tmp) / "results.json"
        command = [sys.executable, str(RUNNER), str(plugin_dir), "--json", str(out)]
        env = dict(os.environ)
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True, timeout=timeout, env=env,
            )
        except subprocess.TimeoutExpired:
            return {
                "plugin": plugin_dir.name,
                "plugin_dir": str(plugin_dir),
                "checks": [{"name": "runner", "status": "fail",
                            "detail": f"timed out after {timeout} s",
                            "duration_ms": timeout * 1000}],
                "elapsed_ms": (time.perf_counter() - started) * 1000,
                "returncode": None,
            }
        except Exception as exc:
            return {
                "plugin": plugin_dir.name,
                "plugin_dir": str(plugin_dir),
                "checks": [{"name": "runner", "status": "error",
                            "detail": str(exc), "duration_ms": 0}],
                "elapsed_ms": (time.perf_counter() - started) * 1000,
                "returncode": None,
            }

        if out.is_file():
            try:
                data = json.loads(out.read_text(encoding="utf-8"))
            except Exception as exc:
                data = {"plugin": plugin_dir.name, "checks": [
                    {"name": "runner", "status": "error",
                     "detail": f"invalid runner JSON: {exc}", "duration_ms": 0}]}
        else:
            detail = f"runner exited {completed.returncode}"
            if completed.stderr:
                detail += ": " + completed.stderr.strip().splitlines()[-1][:300]
            data = {"plugin": plugin_dir.name, "checks": [
                {"name": "runner", "status": "fail", "detail": detail,
                 "duration_ms": 0}]}
    data.setdefault("plugin_dir", str(plugin_dir))
    data["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
    data["returncode"] = completed.returncode
    data["stdout"] = completed.stdout
    data["stderr"] = completed.stderr
    return data


def summarize(report: Dict[str, Any]) -> Dict[str, int]:
    counts = {"pass": 0, "fail": 0, "skip": 0, "error": 0}
    for check in report.get("checks", []):
        counts[check.get("status", "error")] = counts.get(
            check.get("status", "error"), 0) + 1
    counts["total"] = sum(counts.values())
    counts["ok"] = counts["fail"] == 0 and counts["error"] == 0
    return counts


def junit_xml(report: Dict[str, Any]) -> str:
    """JUnit XML for CI systems; one testcase per check."""
    plugin = str(report.get("plugin") or "plugin")
    checks = report.get("checks", [])
    counts = summarize(report)
    failures = counts["fail"] + counts["error"]
    skipped = counts["skip"]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<testsuites name="qah-plugin-tester" tests="{len(checks)}" '
        f'failures="{failures}" errors="0" skipped="{skipped}">',
        f'  <testsuite name={quoteattr(plugin)} tests="{len(checks)}" '
        f'failures="{failures}" errors="0" skipped="{skipped}" '
        f'time="{float(report.get("elapsed_ms", 0)) / 1000:.3f}">',
    ]
    for check in checks:
        name = str(check.get("name", "check"))
        status = str(check.get("status", "error"))
        detail = str(check.get("detail", ""))
        seconds = float(check.get("duration_ms", 0)) / 1000
        lines.append(f'    <testcase classname={quoteattr(plugin)} '
                     f'name={quoteattr(name)} time="{seconds:.3f}">')
        if status in ("fail", "error"):
            lines.append(f'      <failure message={quoteattr(detail)}>'
                         f'{escape(detail)}</failure>')
        elif status == "skip":
            lines.append(f'      <skipped message={quoteattr(detail)}/>')
        lines.append("    </testcase>")
    lines.append("  </testsuite>")
    lines.append("</testsuites>")
    return "\n".join(lines) + "\n"


def write_junit(report: Dict[str, Any], path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(junit_xml(report), encoding="utf-8")
    return path
