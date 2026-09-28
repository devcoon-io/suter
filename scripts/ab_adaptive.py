#!/usr/bin/env python3
"""A/B a test with and without adaptive waits.

Runs the target twice -- once as-is, once with install_adaptive_waits() -- and
reports wall clock, pass/fail, AND the recorded steps for both.

Comparing verdicts alone is not enough, and this script learned that the hard
way. At _QUIET_MS = 150 test_ongoing_projects_set PASSED under both modes while
observing different facts: baseline saw 103 kanban cards and clicked the "All"
button, adaptive saw 70 and never found it. The assertion is a range check, so
both were green. A test that silently stops looking at the thing it was written
to look at is worse than one that fails, because nobody investigates green.

So the steps recorded in docs/artifacts/<slug>/<slug>.json are diffed too, and
a step-text difference is reported as loudly as a verdict flip.

Usage:
    python3 scripts/ab_adaptive.py tests/path/to/test_x.py
"""
import sys
sys.dont_write_bytecode = True

import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from run_suite import _resolve_result_json  # reuse the runner's own resolution


SHIM = """
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, {root!r})
from utils.wait_helper import install_adaptive_waits
stats = install_adaptive_waits()
import runpy
sys.argv = [{target!r}] + {extra!r}
try:
    runpy.run_path({target!r}, run_name="__main__")
except SystemExit:
    pass
print("__ADAPTIVE_STATS__" + __import__("json").dumps(stats))
"""


def verdict(target):
    rj = _resolve_result_json(ROOT / target, ROOT / "docs" / "artifacts")
    if not rj.exists():
        return "NO-REPORT"
    try:
        return json.load(open(rj)).get("overall_status", "?")
    except Exception:
        return "UNREADABLE"


def steps(target):
    """The ordered step descriptions the test recorded, i.e. what it observed."""
    rj = _resolve_result_json(ROOT / target, ROOT / "docs" / "artifacts")
    if not rj.exists():
        return []
    try:
        return [f"[{s.get('status')}] {s.get('step')}"
                for s in json.load(open(rj)).get("steps", [])]
    except Exception:
        return []


def run(cmd, env):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    return time.time() - t0, p.stdout + p.stderr


def main():
    target = sys.argv[1]
    extra = sys.argv[2:] or ["--headless"]
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.setdefault(
        "PLAYWRIGHT_BROWSERS_PATH", "/Users/romanklym/Library/Caches/ms-playwright"
    )

    print(f"[A] baseline  {target}")
    a_wall, _ = run([sys.executable, target] + extra, env)
    a_verdict = verdict(target)
    a_steps = steps(target)

    print(f"[B] adaptive  {target}")
    shim = SHIM.format(root=str(ROOT), target=target, extra=extra)
    shim_path = Path("/tmp/suterrun/_shim.py")
    shim_path.parent.mkdir(parents=True, exist_ok=True)
    shim_path.write_text(shim)
    b_wall, b_out = run([sys.executable, str(shim_path)], env)
    b_verdict = verdict(target)
    b_steps = steps(target)

    stats = {}
    for line in b_out.splitlines():
        if line.startswith("__ADAPTIVE_STATS__"):
            stats = json.loads(line[len("__ADAPTIVE_STATS__"):])

    print("\n" + "=" * 64)
    print(f"target        : {target}")
    print(f"baseline      : {a_wall:7.1f} s   verdict={a_verdict}")
    print(f"adaptive      : {b_wall:7.1f} s   verdict={b_verdict}")
    if a_wall:
        print(f"speed-up      : {a_wall / max(b_wall, 0.01):5.2f}x   saved {a_wall - b_wall:6.1f} s")
    if stats:
        print(f"waits patched : {stats['calls']}  "
              f"budget {stats['budget_ms']/1000:.1f}s -> actual {stats['actual_ms']/1000:.1f}s")
    ok = (a_verdict == b_verdict)
    print(f"VERDICT MATCH : {'YES' if ok else 'NO  <-- adaptive changed the outcome'}")

    same_steps = (a_steps == b_steps)
    print(f"STEPS MATCH   : {'YES' if same_steps else 'NO  <-- adaptive changed what the test SAW'}")
    if not same_steps:
        import difflib
        print("-" * 64)
        for line in difflib.unified_diff(a_steps, b_steps, "baseline", "adaptive",
                                         lineterm="", n=1):
            print("  " + line)
        print("-" * 64)
        print("  A step-text difference with matching verdicts is the dangerous")
        print("  case: the test is green while no longer checking what it checked.")
    print("=" * 64)

    if not (ok and same_steps):
        sys.exit(1)


if __name__ == "__main__":
    main()
