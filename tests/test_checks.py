"""The tester's own contract: run it against good and broken plugins."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import qah_plugin_tester_cli as cli  # noqa: E402
import tester_core  # noqa: E402
from tests.support import BAD_WIDGET, EMPTY, GOOD, HEADLESS, build_plugin  # noqa: E402


class ChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, plugin, **kwargs):
        report = tester_core.run(plugin, timeout=120)
        return report, {item["name"]: item["status"]
                        for item in report["checks"]}

    def test_good_plugin(self):
        plugin = build_plugin(self.root, GOOD)
        report, statuses = self._run(plugin)
        self.assertEqual(statuses["manifest"], "pass")
        self.assertEqual(statuses["import"], "pass")
        self.assertEqual(statuses["instantiate"], "pass")
        self.assertEqual(statuses["widget"], "pass")
        self.assertIn(statuses["runtime"], ("pass", "skip"))
        self.assertTrue(tester_core.summarize(report)["ok"])

    def test_bad_manifest_short_circuits(self):
        plugin = build_plugin(self.root, GOOD, manifest_override={"version": ""})
        report, statuses = self._run(plugin)
        self.assertEqual(statuses["manifest"], "fail")
        self.assertEqual(statuses["widget"], "skip")
        self.assertFalse(tester_core.summarize(report)["ok"])

    def test_bad_widget(self):
        plugin = build_plugin(self.root, BAD_WIDGET)
        report, statuses = self._run(plugin)
        self.assertEqual(statuses["widget"], "fail")
        detail = next(item["detail"] for item in report["checks"]
                      if item["name"] == "widget")
        self.assertIn("exploded", detail)
        self.assertFalse(tester_core.summarize(report)["ok"])

    def test_missing_id_is_accepted(self):
        plugin = build_plugin(self.root, GOOD)
        manifest = json.loads((plugin / "manifest.json").read_text())
        manifest.pop("id")
        (plugin / "manifest.json").write_text(json.dumps(manifest))
        report, statuses = self._run(plugin)
        self.assertEqual(statuses["manifest"], "pass")
        self.assertTrue(tester_core.summarize(report)["ok"])

    def test_headless_plugin_with_menu(self):
        plugin = build_plugin(self.root, HEADLESS, plugin_id="headless_plugin")
        report, statuses = self._run(plugin)
        self.assertEqual(statuses["widget"], "pass")
        detail = next(item["detail"] for item in report["checks"]
                      if item["name"] == "widget")
        self.assertIn("headless", detail)
        self.assertTrue(tester_core.summarize(report)["ok"])

    def test_no_plugin_class(self):
        plugin = build_plugin(self.root, EMPTY)
        report, statuses = self._run(plugin)
        self.assertEqual(statuses["import"], "fail")
        self.assertFalse(tester_core.summarize(report)["ok"])

    def test_id_must_match_folder(self):
        plugin = build_plugin(self.root, GOOD, plugin_id="other_name",
                              manifest_override={"id": "demo_plugin"})
        report, statuses = self._run(plugin)
        self.assertEqual(statuses["manifest"], "fail")

    def test_junit(self):
        plugin = build_plugin(self.root, BAD_WIDGET)
        report = tester_core.run(plugin, timeout=120)
        xml = tester_core.junit_xml(report)
        self.assertIn("<testsuite", xml)
        self.assertIn("<failure", xml)
        self.assertIn('name="widget"', xml)
        path = tester_core.write_junit(report, self.root / "junit.xml")
        self.assertTrue(path.is_file())

    def test_cli_exit_codes(self):
        good = build_plugin(self.root, GOOD, plugin_id="good_plugin")
        bad = build_plugin(self.root, BAD_WIDGET, plugin_id="bad_plugin")
        self.assertEqual(cli.main([str(good), "--quiet"]), 0)
        self.assertEqual(cli.main([str(bad), "--quiet"]), 1)

    def test_progress_events(self):
        plugin = build_plugin(self.root, GOOD)
        events = []
        report = tester_core.run(
            plugin, timeout=120,
            progress=lambda done, total, name, status: events.append(
                (done, total, name, status)))
        self.assertEqual(len(events), 7)
        self.assertEqual(events[-1][:2], (7, 7))
        self.assertEqual({event[2] for event in events},
                         {"manifest", "files", "import", "instantiate",
                          "menu", "widget", "runtime"})
        self.assertNotIn("@@", report.get("stdout", ""))

    def test_timeout(self):
        plugin = build_plugin(self.root, GOOD)
        report = tester_core.run(plugin, timeout=0.001)
        statuses = {item["name"]: item["status"] for item in report["checks"]}
        self.assertIn("runner", statuses)
        self.assertFalse(tester_core.summarize(report)["ok"])


if __name__ == "__main__":
    unittest.main()
