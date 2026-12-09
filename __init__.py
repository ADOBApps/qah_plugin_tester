"""QAH Plugin Tester - headless contract tests for QAH plugins.

GPLv3 or later.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

try:
    from PySide6.QtCore import QObject
    from PySide6.QtGui import QAction, QIcon
    from PySide6.QtWidgets import QWidget
    _HAS_QT = True
except Exception:                     # headless import (CLI/CI)
    QObject = object                  # type: ignore
    QAction = QIcon = QWidget = None  # type: ignore
    _HAS_QT = False

try:
    from plugins.libs.plugin_manager import PluginInfo
except Exception:
    PluginInfo = object  # type: ignore


class QAHPluginTester(QObject):
    def __init__(self, plugin_info: PluginInfo):
        super().__init__()
        self.plugin_info = plugin_info
        self.ui_widget: Optional[QWidget] = None
        self.icon: Optional[QIcon] = None
        icon_path = Path(__file__).parent / "icon.png"
        if _HAS_QT and icon_path.is_file():
            self.icon = QIcon(str(icon_path))

    def initialize(self) -> bool:
        logging.info("Initializing %s v%s", self.plugin_info.name,
                     self.plugin_info.version)
        return True

    def get_widget(self) -> Optional[QWidget]:
        if not _HAS_QT:
            return None
        if self.ui_widget is None:
            try:
                from .tester_widget import PluginTesterWidget

                self.ui_widget = PluginTesterWidget(self)
            except Exception as exc:
                logging.error("Could not build the tester: %s", exc)
                logging.debug("Traceback", exc_info=True)
                from PySide6.QtWidgets import QLabel

                label = QLabel(f"QAH Plugin Tester could not start:\n{exc}")
                label.setWordWrap(True)
                return label
        return self.ui_widget

    def open_tester(self):
        widget = self.get_widget()
        if widget is not None:
            widget.show()
            widget.raise_()
            widget.activateWindow()
        return widget

    def get_menu_actions(self):
        if not _HAS_QT:
            return []
        action = QAction("QAH Plugin Tester", self)
        if self.icon is not None:
            action.setIcon(self.icon)
        action.setToolTip("Headless contract tests for QAH plugins")
        action.triggered.connect(self.open_tester)
        return [action]

    def cleanup(self):
        if self.ui_widget is not None:
            try:
                if hasattr(self.ui_widget, "cleanup"):
                    self.ui_widget.cleanup()
            finally:
                self.ui_widget.deleteLater()
                self.ui_widget = None


Plugin = QAHPluginTester
