#!/usr/bin/env python3
"""Run one test with wait_for_timeout instrumented, to get the REAL sleep cost.

The static grep over the suite counts call *sites*, which is only an upper
bound: branches not taken cost nothing, loops cost more than once. This runs
an actual test against staging with Page.wait_for_timeout wrapped, so the
number reported is what the run genuinely spent sleeping.

Usage:
    python3 scripts/measure_sleep.py tests/path/to/test_x.py [--headless]
"""
import sys
sys.dont_write_bytecode = True

import runpy
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from playwright.sync_api import Page

_slept_ms = 0
_calls = Counter()
_orig = Page.wait_for_timeout


def _tracked(self, timeout):
    global _slept_ms
    _slept_ms += timeout
    _calls[int(timeout)] += 1
    return _orig(self, timeout)


Page.wait_for_timeout = _tracked

if __name__ == "__main__":
    target = sys.argv[1]
    sys.argv = [target] + sys.argv[2:]
    wall0 = time.time()
    code = 0
    try:
        runpy.run_path(target, run_name="__main__")
    except SystemExit as e:
        code = e.code or 0
    except Exception as e:  # noqa: BLE001
        print(f"\n[measure] test raised: {type(e).__name__}: {e}")
        code = 1
    wall = time.time() - wall0

    print("\n" + "=" * 62)
    print(f"[measure] {target}")
    print(f"[measure] wall clock      : {wall:8.1f} s")
    print(f"[measure] actual sleeping : {_slept_ms / 1000:8.1f} s "
          f"({_slept_ms / 10.0 / max(wall, 0.01):.1f}% of wall)")
    print(f"[measure] sleep calls     : {sum(_calls.values())}")
    top = sorted(_calls.items(), key=lambda x: -x[0] * x[1])[:6]
    for dur, n in top:
        print(f"[measure]   {dur:6d} ms x {n:4d} = {dur * n / 1000:7.1f} s")
    print("=" * 62)
    sys.exit(code)
