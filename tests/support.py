"""Build throw-away plugin folders for the tester's own tests."""
from __future__ import annotations

import json
from pathlib import Path

GOOD = '''\
from PySide6.QtWidgets import QWidget


class Plugin:
    def __init__(self, info):
        self.info = info

    def initialize(self):
        return True

    def get_widget(self):
        widget = QWidget()
        widget.setMinimumSize(240, 120)
        return widget

    def cleanup(self):
        pass
'''

BAD_WIDGET = '''\
class Plugin:
    def __init__(self, info):
        self.info = info

    def get_widget(self):
        raise RuntimeError("widget exploded")
'''

EMPTY = "VALUE = 1\n"


def build_plugin(root: Path, source: str = GOOD, *, plugin_id: str = "demo_plugin",
                 manifest_override: dict | None = None) -> Path:
    plugin = Path(root) / plugin_id
    plugin.mkdir(parents=True, exist_ok=True)
    manifest = {
        "name": "Demo", "id": plugin_id, "version": "1.0.0",
        "author": "test", "description": "demo", "type": "python",
        "category": "tools", "main": "__init__.py", "dependencies": [],
    }
    if manifest_override:
        manifest.update(manifest_override)
    (plugin / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (plugin / "__init__.py").write_text(source)
    return plugin


HEADLESS = '''\
from PySide6.QtGui import QAction


class Plugin:
    def __init__(self, info):
        self.info = info

    def get_widget(self):
        return None

    def get_menu_actions(self):
        return [QAction("action", None)]
'''
