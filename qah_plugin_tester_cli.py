#!/usr/bin/env python3
"""Run the QAH plugin contract checks from a terminal (CI friendly)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tester_core import run, summarize, write_junit


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="QAH plugin contract checks")
    parser.add_argument("plugin_dir", help="plugin folder (with manifest.json)")
    parser.add_argument("--junit", help="write a JUnit XML report here")
    parser.add_argument("--json", dest="json_out", help="write the raw report here")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    report = run(args.plugin_dir, timeout=args.timeout)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.junit:
        write_junit(report, args.junit)
    counts = summarize(report)
    if not args.quiet:
        print(f"{report.get('plugin')}: {counts['total']} checks, "
              f"{counts['fail']} failed, {counts['skip']} skipped")
        for check in report.get("checks", []):
            print(f"  [{check.get('status', '?'):4s}] {check.get('name')}: "
                  f"{check.get('detail', '')}")
        print(f"  elapsed {report.get('elapsed_ms', 0):.0f} ms")
    return 0 if counts["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
