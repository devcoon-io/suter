#!/usr/bin/env python3
"""
Run tests from test_suite.json configuration file.

Usage:
    python3 run_suite.py <suite_name> [--headless] [--record-video]
    
Examples:
    python3 run_suite.py quick_test
    python3 run_suite.py warmair_all --record-video
    python3 run_suite.py e4r_all_apps --headless
    python3 run_suite.py custom --record-video
"""

import sys
sys.dont_write_bytecode = True

import argparse
import json
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime

# Lock used to serialize stdout writes when running tests in parallel,
# so per-test output blocks don't interleave on screen.
_PRINT_LOCK = threading.Lock()

# Colors for terminal output
class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'

def load_test_suite(suite_name):
    """Load test suite configuration from JSON file."""
    config_file = Path(__file__).parent / "test_suite.json"
    
    if not config_file.exists():
        print(f"{Colors.FAIL}Error: test_suite.json not found{Colors.ENDC}")
        sys.exit(1)
    
    with open(config_file, 'r') as f:
        config = json.load(f)
    
    if suite_name not in config.get("suites", {}):
        print(f"{Colors.FAIL}Error: Suite '{suite_name}' not found in test_suite.json{Colors.ENDC}")
        print(f"\nAvailable suites:")
        for name, suite in config.get("suites", {}).items():
            print(f"  - {Colors.OKBLUE}{name}{Colors.ENDC}: {suite.get('description', 'No description')}")
        sys.exit(1)
    
    return config["suites"][suite_name]

def _check_test_passed(result, result_json):
    """Check whether a test run passed based on its JSON result or exit code."""
    if result_json.exists():
        try:
            with open(result_json, 'r') as f:
                test_result = json.load(f)
            return test_result.get("overall_status") == "pass"
        except Exception:
            return result.returncode == 0
    return result.returncode == 0


def _run_child(cmd, cwd, env, stream_live):
    """Run the child test process, capturing stdout+stderr.

    When ``stream_live`` is True (serial mode) the child's output is also
    teed to our stdout in real time, so the user keeps live progress *and*
    we still hold the full transcript to print on failure. When False
    (parallel mode) the transcript is collected silently to avoid
    interleaving with sibling workers.

    Returns a SimpleNamespace with ``returncode`` and ``stdout``
    (combined stdout+stderr; we merge them so screenshots/tracebacks read
    in chronological order).
    """
    from types import SimpleNamespace

    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    captured = []
    assert proc.stdout is not None
    for line in proc.stdout:
        captured.append(line)
        if stream_live:
            sys.stdout.write(line)
            sys.stdout.flush()
    proc.wait()
    return SimpleNamespace(returncode=proc.returncode, stdout="".join(captured), stderr="")


def run_test_file(
    test_path,
    headless=False,
    record_video=False,
    zoom=None,
    retries=1,
    capture_output=False,
    progress_prefix="",
):
    """Run a single test file with automatic retry on failure.

    If the test fails on the first attempt it is immediately retried once.
    * Retry succeeds → successful artifacts are kept, reported as passed.
    * Retry fails    → failed artifacts are kept, reported as failed.

    When ``capture_output`` is True (parallel mode), the child process's
    stdout/stderr is buffered silently and printed as a single atomic block
    once the test finishes — so concurrent runs don't interleave on screen.
    When False (serial mode) output streams live AND is captured, so a
    failed test's output is also re-shown in the end-of-suite summary.

    Returns a dict: {"passed": bool, "retried": bool, "output": str|None}.
    ``output`` is the failing child's combined transcript (only present on
    failure; None on success).
    """
    project_root = Path(__file__).parent
    test_file = project_root / test_path

    if not test_file.exists():
        with _PRINT_LOCK:
            print(f"{Colors.FAIL}Test file not found: {test_path}{Colors.ENDC}")
        return {"passed": False, "retried": False, "output": None}

    # Build command — use sys.executable on Windows
    import platform
    if platform.system() == "Windows":
        cmd = [sys.executable, str(test_file)]
    else:
        cmd = ["python3", str(test_file)]

    if headless:
        cmd.append("--headless")

    if record_video:
        cmd.append("--record-video")

    # Resolve artifact paths
    test_slug = test_file.stem
    artifact_dir = project_root / "docs" / "artifacts" / test_slug
    result_json = artifact_dir / f"{test_file.stem}.json"

    # Set environment variable to prevent __pycache__ creation
    import os
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    if zoom is not None:
        env['PLAYWRIGHT_ZOOM'] = str(zoom)

    label = f"{progress_prefix}{test_file.name}" if progress_prefix else test_file.name
    stream_live = not capture_output

    max_attempts = 1 + retries
    attempt_start = datetime.now()
    last_output = ""
    for attempt in range(1, max_attempts + 1):
        is_retry = attempt > 1

        if stream_live:
            if is_retry:
                print(f"\n{Colors.WARNING}⟳  Retrying: {label} (attempt {attempt}/{max_attempts}){Colors.ENDC}")
            else:
                print(f"\n{'='*60}")
                print(f"{Colors.BOLD}Running: {label}{Colors.ENDC}")
                print(f"{'='*60}")

        if is_retry and artifact_dir.exists():
            # Wipe artifacts so the retry starts clean
            shutil.rmtree(artifact_dir, ignore_errors=True)

        attempt_start = datetime.now()
        try:
            result = _run_child(cmd, project_root, env, stream_live=stream_live)
            last_output = result.stdout or ""
            test_passed = _check_test_passed(result, result_json)
        except Exception as e:
            with _PRINT_LOCK:
                print(f"{Colors.FAIL}✗ {label}: ERROR - {e}{Colors.ENDC}")
            test_passed = False
            last_output = str(e)

        if test_passed:
            elapsed = (datetime.now() - attempt_start).total_seconds()
            with _PRINT_LOCK:
                if is_retry:
                    print(f"{Colors.OKGREEN}✓ {label}: PASSED (on retry, {elapsed:.1f}s){Colors.ENDC}")
                else:
                    print(f"{Colors.OKGREEN}✓ {label}: PASSED ({elapsed:.1f}s){Colors.ENDC}")
            return {"passed": True, "retried": is_retry, "output": None}

        # Failed – if we still have retries left, log and continue
        if attempt < max_attempts:
            with _PRINT_LOCK:
                print(f"{Colors.WARNING}✗ {label}: FAILED – will retry automatically{Colors.ENDC}")

    elapsed = (datetime.now() - attempt_start).total_seconds()
    # Exhausted all attempts.
    # - In capture mode (parallel) we dump the transcript here so the user
    #   sees why it failed near the per-worker progress line.
    # - In live mode (serial) the transcript already scrolled past; we
    #   return it so main() can re-print it in the end-of-suite summary.
    with _PRINT_LOCK:
        if capture_output and last_output:
            print(f"\n{'='*60}")
            print(f"{Colors.FAIL}✗ {label}: FAILED (after retry, {elapsed:.1f}s){Colors.ENDC}")
            print(f"{'='*60}")
            print(last_output, end="" if last_output.endswith("\n") else "\n")
        else:
            print(f"{Colors.FAIL}✗ {label}: FAILED (after retry, {elapsed:.1f}s){Colors.ENDC}")
    return {"passed": False, "retried": True, "output": last_output or None}

def main():
    parser = argparse.ArgumentParser(
        description="Run test suite from test_suite.json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 run_suite.py quick_test
  python3 run_suite.py warmair_all --record-video
  python3 run_suite.py e4r_all_apps --headless
  python3 run_suite.py custom --record-video
        """
    )
    
    parser.add_argument(
        "suite",
        nargs="?",
        default=None,
        help="Name of the test suite to run (defined in test_suite.json)"
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=False,
        help="Run tests in headless mode (no visible browser)"
    )
    parser.add_argument(
        "--record-video",
        action="store_true",
        default=False,
        help="Record video of test execution (only works in non-headless mode). Videos are kept only for failed tests; passing tests' videos are discarded."
    )
    parser.add_argument(
        "--zoom",
        type=float,
        default=1.0,
        metavar="LEVEL",
        help="Browser zoom level (default: 1.0 for 100%%). Applied to tests that support PLAYWRIGHT_ZOOM env var."
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=1,
        metavar="N",
        help="Number of retry attempts on failure (default: 1, use 0 to run once with no retry)"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        metavar="N",
        help="Number of tests to run in parallel (default: 4, use 1 for serial). "
             "Each worker spawns its own browser, so headed mode will open N windows."
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List available test suites and exit"
    )
    
    args = parser.parse_args()
    
    # List suites if requested
    if args.list:
        config_file = Path(__file__).parent / "test_suite.json"
        with open(config_file, 'r') as f:
            config = json.load(f)
        
        print(f"\n{Colors.BOLD}Available Test Suites:{Colors.ENDC}")
        print("="*60)
        for name, suite in config.get("suites", {}).items():
            print(f"\n{Colors.OKBLUE}{name}{Colors.ENDC}")
            print(f"  Description: {suite.get('description', 'No description')}")
            print(f"  Tests: {len(suite.get('tests', []))}")
        print()
        sys.exit(0)
    
    # Require a suite name when not listing
    if args.suite is None:
        parser.error("a suite name is required (or use --list to see available suites)")

    # Load test suite
    suite = load_test_suite(args.suite)
    tests = suite.get("tests", [])
    
    if not tests:
        print(f"{Colors.WARNING}Warning: Suite '{args.suite}' has no tests defined{Colors.ENDC}")
        sys.exit(0)
    
    workers = max(1, args.workers)
    # Don't spawn more workers than there are tests — saves on bookkeeping.
    workers = min(workers, len(tests))

    # ── Language-pollution guard ────────────────────────────────────────────
    # A few tests switch the shared account's persisted preferredLanguage
    # (test_language_{german,french}, CRM/lead-source *_de/*_fr). If one is
    # killed before its finally-block resets, every later/concurrent test sees
    # the wrong language and fails on English selectors (e.g. "Hot Water" vs
    # "Heisswasser"). So reset to EN up front, keep language-changers OUT of the
    # parallel batch, and run them serially LAST (resetting EN after each).
    from utils.language_guard import is_language_changing, reset_language_to_en
    _project_root = Path(__file__).parent
    lang_tests = [t for t in tests if is_language_changing(_project_root / t)]
    normal_tests = [t for t in tests if t not in set(lang_tests)]
    if lang_tests:
        print(f"{Colors.OKCYAN}Language guard: {len(lang_tests)} language-changing "
              f"test(s) will run serially last; resetting account language to EN…{Colors.ENDC}")
        reset_language_to_en(headless=True)

    # Print suite info
    print(f"\n{'='*60}")
    print(f"{Colors.BOLD}Test Suite: {args.suite}{Colors.ENDC}")
    print(f"{'='*60}")
    print(f"Description: {suite.get('description', 'No description')}")
    print(f"Tests to run: {len(tests)}")
    print(f"Headless mode: {args.headless}")
    print(f"Record video: {args.record_video}")
    print(f"Workers: {workers}")
    if args.zoom is not None:
        print(f"Zoom level: {int(args.zoom * 100)}%")

    if workers > 1 and not args.headless:
        print(
            f"{Colors.WARNING}Warning: running {workers} workers in headed mode "
            f"will open {workers} browser windows simultaneously. "
            f"Pass --headless to run them invisibly.{Colors.ENDC}"
        )

    # Run tests — normal tests first (parallel per --workers), then the
    # language-changing tests serially and LAST so they can't pollute the batch.
    start_time = datetime.now()
    total = len(tests)
    batch = normal_tests if lang_tests else tests

    if workers == 1 or not batch:
        # Serial path — stream child output live, preserving the original UX.
        results = []
        for idx, test_path in enumerate(batch, start=1):
            prefix = f"[{idx}/{total}] "
            outcome = run_test_file(
                test_path, args.headless, args.record_video, args.zoom, args.retries,
                capture_output=False, progress_prefix=prefix,
            )
            results.append({
                "test": test_path,
                "passed": outcome["passed"],
                "retried": outcome["retried"],
                "output": outcome.get("output"),
            })
    else:
        # Parallel path — buffer per-test output so blocks stay coherent.
        results_by_path = {}

        def _run(idx, test_path):
            outcome = run_test_file(
                test_path, args.headless, args.record_video, args.zoom, args.retries,
                capture_output=True, progress_prefix=f"[{idx}/{total}] ",
            )
            return test_path, outcome

        with ThreadPoolExecutor(max_workers=min(workers, len(batch))) as pool:
            futures = [
                pool.submit(_run, idx, test_path)
                for idx, test_path in enumerate(batch, start=1)
            ]
            for fut in as_completed(futures):
                test_path, outcome = fut.result()
                results_by_path[test_path] = outcome

        # Preserve suite ordering in the summary.
        results = [
            {
                "test": test_path,
                "passed": results_by_path[test_path]["passed"],
                "retried": results_by_path[test_path]["retried"],
                "output": results_by_path[test_path].get("output"),
            }
            for test_path in batch
        ]

    # Language-changing tests: serial, last, and reset the account to EN after
    # each — so a killed/failed one can't leave the shared account polluted.
    for offset, test_path in enumerate(lang_tests, start=1):
        idx = len(batch) + offset
        outcome = run_test_file(
            test_path, args.headless, args.record_video, args.zoom, args.retries,
            capture_output=(workers > 1), progress_prefix=f"[{idx}/{total}] ",
        )
        results.append({
            "test": test_path,
            "passed": outcome["passed"],
            "retried": outcome["retried"],
            "output": outcome.get("output"),
        })
        reset_language_to_en(headless=True)
    
    end_time = datetime.now()
    duration = end_time - start_time
    
    passed = sum(1 for r in results if r["passed"])
    failed = len(results) - passed
    retried = sum(1 for r in results if r["retried"])
    failed_names = [Path(r["test"]).name for r in results if not r["passed"]]

    # 1) Print failed-test transcripts FIRST so the suite summary stays the
    #    last thing on screen for big runs.
    failures_with_output = [r for r in results if not r["passed"] and r.get("output")]
    if failures_with_output:
        print(f"\n{Colors.BOLD}{Colors.FAIL}FAILED TEST OUTPUT{Colors.ENDC}")
        for r in failures_with_output:
            test_name = Path(r["test"]).name
            print(f"\n{'='*60}")
            print(f"{Colors.FAIL}✗ {test_name}{Colors.ENDC}")
            print(f"{'='*60}")
            output = r["output"]
            print(output, end="" if output.endswith("\n") else "\n")

    # 2) Per-test pass/fail roster + counts.
    print(f"\n{'='*60}")
    print(f"{Colors.BOLD}TEST SUITE SUMMARY: {args.suite}{Colors.ENDC}")
    print(f"{'='*60}")
    for result in results:
        test_name = Path(result["test"]).name
        if result["passed"] and result["retried"]:
            status = f"{Colors.OKGREEN}✓ PASSED (on retry){Colors.ENDC}"
        elif result["passed"]:
            status = f"{Colors.OKGREEN}✓ PASSED{Colors.ENDC}"
        elif result["retried"]:
            status = f"{Colors.FAIL}✗ FAILED (after retry){Colors.ENDC}"
        else:
            status = f"{Colors.FAIL}✗ FAILED{Colors.ENDC}"
        print(f"{status}: {test_name}")

    # 3) Compact "failed tests" recap — easier to scan than the roster above
    #    when most tests passed.
    if failed_names:
        print(f"\n{Colors.BOLD}{Colors.FAIL}Failed tests ({failed}):{Colors.ENDC}")
        for name in failed_names:
            print(f"  {Colors.FAIL}✗{Colors.ENDC} {name}")

    print(f"\n{Colors.BOLD}Total:{Colors.ENDC} {len(results)} tests")
    print(f"{Colors.OKGREEN}Passed:{Colors.ENDC} {passed}")
    print(f"{Colors.FAIL}Failed:{Colors.ENDC} {failed}")
    if retried:
        print(f"{Colors.WARNING}Retried:{Colors.ENDC} {retried}")
    print(f"{Colors.BOLD}Duration:{Colors.ENDC} {duration}")
    print(f"{'='*60}")

    # 4) Final single-line tally — guaranteed to be the last thing on
    #    screen even when the terminal scrollback is short.
    if failed == 0:
        tally = (f"{Colors.OKGREEN}{Colors.BOLD}RESULT: {passed}/{len(results)} passed "
                 f"in {duration}{Colors.ENDC}")
    else:
        tally = (f"{Colors.FAIL}{Colors.BOLD}RESULT: {passed} passed, {failed} failed "
                 f"({len(results)} total) in {duration}{Colors.ENDC}")
    print(tally + "\n")

    # Write machine-readable summary for CI — strip the bulky output blobs
    # since per-test artifact JSONs already hold the same detail.
    summary_path = Path("docs") / "artifacts" / "suite_summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_data = {
        "suite": args.suite,
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "retried": retried,
        "duration": str(duration),
        "tests": [
            {k: v for k, v in r.items() if k != "output"}
            for r in results
        ],
    }
    with open(summary_path, "w") as f:
        json.dump(summary_data, f, indent=2)

    # Exit with appropriate code
    sys.exit(0 if failed == 0 else 1)

if __name__ == "__main__":
    main()
