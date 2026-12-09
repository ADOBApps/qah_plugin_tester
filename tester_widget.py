"""PySide6 UI for the QAH Plugin Tester."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

from . import tester_core


def plugins_dir() -> Path:
    override = os.environ.get("QAH_PLUGINS_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / "QAH" / "plugins" / "python_plugins"


class TestTask(QThread):
    done = Signal(dict)
    progress = Signal(int, int, str, str)

    def __init__(self, plugin_dir: Path, timeout: int, parent=None):
        super().__init__(parent)
        self.plugin_dir = plugin_dir
        self.timeout = timeout

    def run(self):
        self.done.emit(tester_core.run(
            self.plugin_dir, timeout=self.timeout,
            progress=lambda done, total, name, status:
                self.progress.emit(done, total, name, status)))


class PluginTesterWidget(QWidget):
    def __init__(self, plugin=None, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.report: Optional[dict] = None
        self.task: Optional[TestTask] = None
        self._build_ui()
        self.refresh_plugins()

    # -- UI --------------------------------------------------------------
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        title = QLabel("<b>QAH Plugin Tester</b>")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        layout.addWidget(title)
        subtitle = QLabel("Headless contract checks: manifest, files, import, "
                          "instantiate, menu, widget, runtime declaration")
        subtitle.setStyleSheet("color:#6b7280;")
        layout.addWidget(subtitle)

        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.setMinimumWidth(260)
        row.addWidget(QLabel("Installed plugin:"))
        row.addWidget(self.combo, 1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_plugins)
        row.addWidget(refresh)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("…or choose a plugin folder")
        row.addWidget(self.path_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        self.timeout_label = QLabel("timeout 180 s")
        self.timeout_label.setStyleSheet("color:#6b7280;")
        row.addWidget(self.timeout_label)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.run_btn = QPushButton("Run checks")
        self.run_btn.clicked.connect(self.run_checks)
        row.addWidget(self.run_btn)
        self.junit_btn = QPushButton("Export JUnit…")
        self.junit_btn.setEnabled(False)
        self.junit_btn.clicked.connect(self.export_junit)
        row.addWidget(self.junit_btn)
        self.copy_btn = QPushButton("Copy CLI command")
        self.copy_btn.clicked.connect(self.copy_command)
        row.addWidget(self.copy_btn)
        row.addStretch(1)
        layout.addLayout(row)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setTextVisible(True)
        self.progress.setFormat("%v/%m  %p%")
        layout.addWidget(self.progress)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Check", "Status", "Detail", "ms"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)

        self.summary = QLabel("No run yet")
        self.summary.setStyleSheet("color:#6b7280;")
        layout.addWidget(self.summary)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QFont("Consolas", 9))
        self.log.setMaximumHeight(140)
        self.log.setPlaceholderText("Runner output appears here.")
        layout.addWidget(self.log)

    # -- data ------------------------------------------------------------
    def refresh_plugins(self):
        self.combo.clear()
        folder = plugins_dir()
        if not folder.is_dir():
            return
        for child in sorted(folder.iterdir()):
            if (child / "manifest.json").is_file():
                self.combo.addItem(child.name, str(child))

    def browse(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Plugin folder", str(plugins_dir()))
        if folder:
            self.path_edit.setText(folder)

    def _target(self) -> Optional[Path]:
        text = self.path_edit.text().strip()
        if text:
            return Path(text).expanduser()
        data = self.combo.currentData()
        return Path(data) if data else None

    # -- actions ---------------------------------------------------------
    def run_checks(self):
        if self.task is not None and self.task.isRunning():
            QMessageBox.information(self, "QAH Plugin Tester", "A run is already in progress.")
            return
        target = self._target()
        if target is None or not (target / "manifest.json").is_file():
            QMessageBox.warning(self, "QAH Plugin Tester",
                                "Choose a plugin folder with a manifest.json.")
            return
        self.run_btn.setEnabled(False)
        self.junit_btn.setEnabled(False)
        self.table.setRowCount(0)
        self.summary.setText(f"Running {target.name}…")
        self.progress.setRange(0, 0)          # busy until the first event
        self.progress.setVisible(True)
        self.log.clear()
        self.task = TestTask(target, 180, self)
        self.task.progress.connect(self._on_progress)
        self.task.done.connect(self._finished)
        self.task.start()

    def _on_progress(self, done: int, total: int, name: str, status: str):
        if self.progress.maximum() != total:
            self.progress.setRange(0, total)
        self.progress.setValue(done)
        self.summary.setText(f"{done}/{total}  {name}: {status}")

    def _finished(self, report: dict):
        self.report = report
        self.progress.setVisible(False)
        self.run_btn.setEnabled(True)
        self.junit_btn.setEnabled(True)
        self.task = None
        checks = report.get("checks", [])
        self.table.setRowCount(len(checks))
        for row, check in enumerate(checks):
            status = str(check.get("status", ""))
            values = [str(check.get("name", "")), status,
                      str(check.get("detail", "")),
                      f"{float(check.get('duration_ms', 0)):.0f}"]
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                if column == 1:
                    colour = {"pass": "#1b7f3a", "fail": "#b00020",
                              "error": "#b00020", "skip": "#8a6d00"}.get(status)
                    if colour:
                        item.setForeground(QColor(colour))
                self.table.setItem(row, column, item)
        counts = tester_core.summarize(report)
        verdict = "PASS" if counts["ok"] else "FAIL"
        self.summary.setText(
            f"{verdict} — {counts['total']} checks, {counts['fail']} failed, "
            f"{counts['skip']} skipped, {report.get('elapsed_ms', 0):.0f} ms")
        self.log.setPlainText((report.get("stdout") or "")
                              + ("\n" + report["stderr"] if report.get("stderr") else ""))

    def export_junit(self):
        if not self.report:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export JUnit XML", f"{self.report.get('plugin', 'plugin')}.xml",
            "JUnit XML (*.xml);;All files (*)")
        if not path:
            return
        tester_core.write_junit(self.report, path)
        QMessageBox.information(self, "QAH Plugin Tester", f"Written to\n{path}")

    def copy_command(self):
        target = self._target()
        if target is None:
            return
        command = f'python qah_plugin_tester_cli.py "{target}" --junit results.xml'
        QGuiApplication.clipboard().setText(command)
        self.summary.setText("CLI command copied to the clipboard")

    def cleanup(self):
        task = self.task
        if task is not None and task.isRunning():
            task.wait(3000)
        self.task = None
