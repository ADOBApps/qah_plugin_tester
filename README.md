# QAH Plugin Tester

Headless contract tests for QAH plugins: manifest, files, import, plugin
instantiation, menu actions, widget construction/cleanup, and the runtime
declaration. Each plugin runs in its own process, produces JSON and a JUnit XML
for CI. No test file is needed inside the plugin.

## Use

**UI** — open the plugin, pick an installed plugin (or a folder), *Run checks*.
A progress bar follows the seven checks as they run; the table shows
pass/fail/skip with the reason; *Export JUnit* writes the XML.

**CLI**

```bash
python qah_plugin_tester_cli.py ~/QAH/plugins/python_plugins/my_plugin \
    --junit results.xml
```

Exit code 0 when every check passes or is skipped, 1 otherwise.

## Checks

| check | what it verifies |
|---|---|
| `manifest` | valid JSON, required keys, id equals the folder when declared, version X.Y[.Z] |
| `files` | the `main` file exists; a declared icon exists |
| `import` | the package imports; a `Plugin` (or `*Plugin`) class exists |
| `instantiate` | `Plugin(info)` works; `initialize()` does not return `False` |
| `menu` | `get_menu_actions()` returns a list (skipped when absent) |
| `widget` | `get_widget()` returns a `QWidget` offscreen, then `cleanup()`; a headless plugin with menu actions passes |
| `runtime` | `runtime.lock.json` is declared (skipped when absent) |

A failing manifest short-circuits the rest: the remaining checks are reported
as skipped, because nothing downstream can be trusted.

## CI

```yaml
- run: python qah_plugin_tester_cli.py plugins/my_plugin --junit junit.xml
- uses: actions/upload-artifact@v4
  with: {name: junit, path: junit.xml}
```

## Limits

- It checks the contract, not the physics: no numerical assertions.
- The widget check needs PySide6; without it the check is skipped.
- The QAH host is stubbed (`PluginInfo`, `base_plugin`) and the child puts the
  plugin folder *and* its parent on `sys.path`, exactly like the host, so a
  plugin that does `import utils` works.
- `id` is optional in the manifest (the host falls back to the folder name).
