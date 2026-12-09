"""Construct the UI offscreen: catches missing imports the CLI never touches."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6.QtWidgets import QApplication, QProgressBar  # noqa: E402

APP = QApplication.instance() or QApplication([])

from qah_plugin_tester.tester_widget import PluginTesterWidget  # noqa: E402


class WidgetTest(unittest.TestCase):
    def test_construction(self):
        widget = PluginTesterWidget(None)
        try:
            self.assertIsInstance(widget.progress, QProgressBar)
            self.assertFalse(widget.progress.isVisible())
            self.assertTrue(widget.combo.count() >= 0)
            self.assertEqual(widget.table.columnCount(), 4)
        finally:
            widget.cleanup()
            widget.deleteLater()


if __name__ == "__main__":
    unittest.main()
