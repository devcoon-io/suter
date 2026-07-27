#!/usr/bin/env python3
"""
generate_run_report.py

Builds a human-readable run report from a completed suite run.

Reads:
  docs/artifacts/suite_summary.json   — runner verdicts (pass/fail/skip/retried)
  docs/artifacts/<slug>/<slug>.json   — per-test step detail

Writes:
  docs/run-report.md                  — markdown report

Usage:
  python3 scripts/generate_run_report.py
"""

import sys
sys.dont_write_bytecode = True

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "docs" / "artifacts"
SUMMARY = ARTIFACTS / "suite_summary.json"
OUT_MD = ROOT / "docs" / "run-report.md"


def load_detail(test_path):
    """Find the per-test artifact JSON for a test path, if present."""
    stem = Path(test_path).stem
    for candidate in (stem, stem.replace("test_", "", 1)):
        d = ARTIFACTS / candidate
        if d.is_dir():
            for j in d.glob("*.json"):
                try:
                    return json.loads(j.read_text()), candidate
                except Exception:
                    return None, candidate
    return None, None


def first_failed_step(detail):
    if not detail:
        return None
    for step in detail.get("steps", []):
        if step.get("status") == "fail":
            return step
    return None


def status_of(entry):
    # Mirrors run_suite.py's _status_of: newer runs carry an explicit
    # status ("passed"/"failed"/"skipped"); fall back to the bool for
    # summaries written before skip support existed.
    return entry.get("status") or ("passed" if entry.get("passed") else "failed")


def main():
    if not SUMMARY.exists():
        sys.exit(f"No suite summary at {SUMMARY} — run the suite first.")

    data = json.loads(SUMMARY.read_text())
    tests = data.get("tests", [])

    buckets = {"passed": [], "failed": [], "skipped": []}
    flaky = []
    for t in tests:
        st = status_of(t)
        buckets[st].append(t)
        if t.get("retried") and st == "passed":
            flaky.append(t)

    total = len(tests)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    L = []
    L.append("# Suter E2E Suite — Full Run Report")
    L.append("")
    L.append(f"**Generated:** {generated}  ")
    L.append(f"**Suite:** `{data.get('suite')}`  ")
    L.append(f"**Duration:** {data.get('duration')}  ")
    L.append("**Mode:** headless, serial (`--workers 1`), 1 automatic retry per test")
    L.append("")
    L.append("## Summary")
    L.append("")
    L.append("| Result | Count |")
    L.append("|---|---:|")
    L.append(f"| Total tests | {total} |")
    L.append(f"| Passed | {len(buckets['passed'])} |")
    L.append(f"| Failed | {len(buckets['failed'])} |")
    L.append(f"| Skipped (data/environment gaps) | {len(buckets['skipped'])} |")
    L.append(f"| Flaky (passed only on retry) | {len(flaky)} |")
    L.append("")

    if buckets["failed"]:
        L.append("## Failed")
        L.append("")
        for t in buckets["failed"]:
            detail, slug = load_detail(t["test"])
            L.append(f"### `{Path(t['test']).name}`")
            L.append("")
            L.append(f"- Path: `{t['test']}`")
            step = first_failed_step(detail)
            if step:
                L.append(f"- Failed step: **{step.get('step')}**")
                if step.get("error"):
                    err = str(step["error"]).strip().splitlines()[0][:300]
                    L.append(f"- Error: `{err}`")
            if slug:
                L.append(f"- Artifacts: `docs/artifacts/{slug}/`")
            L.append("")
    else:
        L.append("## Failed")
        L.append("")
        L.append("None — every test that ran reached a pass verdict.")
        L.append("")

    if flaky:
        L.append("## Flaky (passed on retry)")
        L.append("")
        L.append("These failed their first attempt and passed on the automatic retry.")
        L.append("")
        for t in flaky:
            L.append(f"- `{Path(t['test']).name}`")
        L.append("")

    if buckets["skipped"]:
        L.append("## Skipped")
        L.append("")
        L.append("Deliberate in-test verdicts — the tenant lacks the data the case needs. "
                 "These are environment gaps, not product defects, and are not retried.")
        L.append("")
        for t in buckets["skipped"]:
            reason = (t.get("reason") or "").strip()
            L.append(f"- `{Path(t['test']).name}`" + (f" — {reason}" if reason else ""))
        L.append("")

    L.append("## Passed")
    L.append("")
    L.append(f"{len(buckets['passed'])} tests passed. Full per-step evidence "
             f"(screenshots per step) is in `docs/artifacts/<test_slug>/` and is "
             f"browsable on the dashboard.")
    L.append("")

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(L))
    print(f"Wrote {OUT_MD}")
    print(f"  total={total} passed={len(buckets['passed'])} "
          f"failed={len(buckets['failed'])} skipped={len(buckets['skipped'])} "
          f"flaky={len(flaky)}")


if __name__ == "__main__":
    main()
