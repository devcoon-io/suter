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
import re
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

# A test signals "this scenario cannot be exercised here" by recording a step
# whose text carries an uppercase SKIP marker -- e.g.
#   "SUD: SKIP - no Sales product configured for this tenant"
# It still writes overall_status "pass", because passing was the only way to
# avoid being scored as a failure. Matching case-sensitively on a word boundary
# keeps prose like "skipped the animation" from being misread as a skip verdict.
_SKIP_MARKER = re.compile(r'\bSKIP\b')

PASSED, FAILED, SKIPPED = "passed", "failed", "skipped"


def _classify_run(result, result_json):
    """Score one child invocation as PASSED, FAILED or SKIPPED.

    A report from an earlier invocation must never mask a crash in the current
    child process, so a non-zero exit is always a failure and a missing report
    is always a failure -- but note the caller wipes every candidate artifact
    directory before each attempt, so "missing" here really does mean this
    invocation wrote nothing.
    """
    if result.returncode != 0:
        return FAILED
    if not result_json.exists():
        return FAILED
    try:
        with open(result_json, 'r') as f:
            test_result = json.load(f)
    except Exception:
        return FAILED

    status = test_result.get("overall_status")
    if status == "skip":
        return SKIPPED
    if status != "pass":
        return FAILED

    # Passing report -- but check whether it passed by declining to run.
    for step in test_result.get("steps", []):
        if _SKIP_MARKER.search(step.get("step") or ""):
            return SKIPPED
    return PASSED


# Failure texts that a rerun cannot change: the test reached a definite verdict
# about missing data or configuration rather than losing a race. Retrying these
# costs a full second execution to arrive at the identical answer.
_DETERMINISTIC_FAILURES = (
    "is configured",          # "No selectable project customer is configured for ..."
    "not configured",
    "no sales product",
    "geocoding failed",
    "google route unsuccessful",
)


def _deterministic_failure_reason(result_json):
    """Return a short reason when a rerun provably cannot change the outcome.

    Deliberately conservative: a Playwright *timeout* is NOT treated as
    deterministic, because a slow staging response really can flip on a second
    attempt. Only failures where the test itself reached an explicit verdict
    are excluded from retry. The bulk of the retry waste in the last run came
    from tests that were genuinely broken -- fixing those, not suppressing
    their retries, is what removes that cost.
    """
    try:
        with open(result_json, 'r') as f:
            test_result = json.load(f)
    except Exception:
        return None

    for step in test_result.get("steps", []):
        if step.get("status") != "fail":
            continue
        details = (step.get("details") or "").strip()
        if not details:
            continue
        # A Playwright timeout may be transient -- let it retry.
        if "Timeout" in details and "exceeded" in details:
            continue
        lowered = details.lower()
        for phrase in _DETERMINISTIC_FAILURES:
            if phrase in lowered:
                return details.splitlines()[0][:90]
        # An explicit assertion the test raised about observed state.
        if details.startswith("Assertion") or "assert" in lowered[:40]:
            return details.splitlines()[0][:90]
    return None


def _skip_reason(result_json):
    """The SKIP step text, for reporting why a test declined to run."""
    try:
        with open(result_json, 'r') as f:
            test_result = json.load(f)
    except Exception:
        return ""
    for step in test_result.get("steps", []):
        text = step.get("step") or ""
        if _SKIP_MARKER.search(text):
            return text
    return test_result.get("skip_reason", "")


def _eval_slug_node(node, consts):
    """Best-effort static evaluation of a ``test_slug`` assignment.

    Handles the two forms that appear in this suite:
      * a plain literal   -- test_slug = "create_offer_dehum_set"
      * an f-string built from module-level constants, optionally
        ``.lower()``/``.upper()``-cased --
            TENANT = "HAG"
            test_slug = f"project_offering_hotwat_{TENANT.lower()}"

    Returns the resolved string, or None when the expression depends on
    anything we can't see without importing the module.
    """
    import ast

    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value

    if isinstance(node, ast.Name):
        return consts.get(node.id)

    # TENANT.lower() / TENANT.upper()
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr in ("lower", "upper") and not node.args:
            base = _eval_slug_node(node.func.value, consts)
            if base is not None:
                return base.lower() if node.func.attr == "lower" else base.upper()
        return None

    if isinstance(node, ast.JoinedStr):
        parts = []
        for piece in node.values:
            if isinstance(piece, ast.Constant) and isinstance(piece.value, str):
                parts.append(piece.value)
            elif isinstance(piece, ast.FormattedValue):
                resolved = _eval_slug_node(piece.value, consts)
                if resolved is None:
                    return None
                parts.append(resolved)
            else:
                return None
        return "".join(parts)

    return None


def _declared_slug(test_file):
    """Statically resolve the ``test_slug`` a test writes its artifacts under.

    Uses the AST rather than a regex: the previous literal-only regex silently
    failed on ``test_slug = f"..."`` (13 project_offering tests) and on tests
    that declare no slug at all because it lives in a shared runner module
    (3 quotation_document_language tests). Both fell back to the filename stem,
    which is *not* where those tests write -- so the runner could never find
    their report and scored 14 passing tests as failures.
    """
    import ast

    try:
        tree = ast.parse(test_file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None

    consts = {}
    slug_node = None
    for stmt in tree.body:
        if not isinstance(stmt, ast.Assign):
            continue
        for target in stmt.targets:
            if not isinstance(target, ast.Name):
                continue
            if target.id == "test_slug":
                slug_node = stmt.value
            elif isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                consts[target.id] = stmt.value.value

    if slug_node is None:
        return None
    return _eval_slug_node(slug_node, consts)


def _candidate_result_jsons(test_file, artifacts_root):
    """Every artifact path this test might plausibly write, best guess first.

    The runner checks these in order and uses the first that exists. Ordering
    matters: a test's *declared* slug always wins over a filename-derived
    guess, so a stale directory left by an unrelated test can never be
    mistaken for this run's report.
    """
    slugs = []

    declared = _declared_slug(test_file)
    if declared:
        slugs.append(declared)

    stem = test_file.stem
    slugs.append(stem)
    # Most tests drop the "test_" prefix for their artifact directory; tests
    # whose slug is computed inside a shared runner module declare nothing
    # locally, so this is the only way to find them statically.
    if stem.startswith("test_"):
        slugs.append(stem[len("test_"):])

    seen = set()
    out = []
    for slug in slugs:
        if slug in seen:
            continue
        seen.add(slug)
        out.append(artifacts_root / slug / f"{slug}.json")
    return out


def _resolve_result_json(test_file, artifacts_root):
    """Pick the artifact path for this test, preferring one that exists."""
    candidates = _candidate_result_jsons(test_file, artifacts_root)
    for path in candidates:
        if path.exists():
            return path
    # Nothing on disk yet (first run, or the child died before writing).
    # Return the best guess so the caller can report a missing report.
    return candidates[0]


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
    adaptive=False,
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

    # Use the interpreter that launched the runner.  Calling a bare
    # ``python3`` can silently fall back to the macOS system Python (3.9),
    # while this suite requires the project's Python 3.12 environment.
    # Keep step output visible when the suite itself is piped through tee.
    cmd = [sys.executable, "-u", str(test_file)]

    if headless:
        cmd.append("--headless")

    if record_video:
        cmd.append("--record-video")

    # Resolve artifact paths. A test may write under its declared ``test_slug``
    # or under a filename-derived directory, so we track every candidate: we
    # wipe them all before an attempt (no stale report can survive to mask a
    # crash) and then look for whichever one the child actually wrote.
    artifacts_root = project_root / "docs" / "artifacts"
    candidate_jsons = _candidate_result_jsons(test_file, artifacts_root)
    candidate_dirs = [p.parent for p in candidate_jsons]

    # Set environment variable to prevent __pycache__ creation
    import os
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    if zoom is not None:
        env['PLAYWRIGHT_ZOOM'] = str(zoom)
    if adaptive:
        env['SUTER_ADAPTIVE_WAITS'] = '1'
        # sitecustomize.py lives at the repo root and is what actually installs
        # the adaptive waits. Python imports it at interpreter startup, but only
        # if the repo root is on sys.path at that moment. The child is launched
        # as `python tests/.../test_x.py`, so Python seeds sys.path with the
        # TEST FILE's directory, never the repo root. Without this the flag is
        # set, sitecustomize is never imported, and the run is byte-identical to
        # a normal one while looking like it opted in.
        existing_pythonpath = env.get('PYTHONPATH', '')
        root_str = str(project_root)
        if root_str not in existing_pythonpath.split(os.pathsep):
            env['PYTHONPATH'] = (
                f"{root_str}{os.pathsep}{existing_pythonpath}"
                if existing_pythonpath else root_str
            )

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

        # Wipe every directory this test might write to, so no report from an
        # earlier attempt (or an earlier suite run) can be mistaken for this
        # invocation's result.
        for candidate_dir in candidate_dirs:
            if candidate_dir.exists():
                shutil.rmtree(candidate_dir, ignore_errors=True)

        attempt_start = datetime.now()
        result_json = candidate_jsons[0]
        try:
            result = _run_child(cmd, project_root, env, stream_live=stream_live)
            last_output = result.stdout or ""
            # Resolve *after* the run: we now know which candidate the child
            # actually wrote, rather than having to guess from the filename.
            result_json = _resolve_result_json(test_file, artifacts_root)
            status = _classify_run(result, result_json)
        except Exception as e:
            with _PRINT_LOCK:
                print(f"{Colors.FAIL}✗ {label}: ERROR - {e}{Colors.ENDC}")
            status = FAILED
            last_output = str(e)

        elapsed = (datetime.now() - attempt_start).total_seconds()

        if status == PASSED:
            with _PRINT_LOCK:
                suffix = "on retry, " if is_retry else ""
                print(f"{Colors.OKGREEN}✓ {label}: PASSED ({suffix}{elapsed:.1f}s){Colors.ENDC}")
            return {"status": PASSED, "passed": True, "retried": is_retry, "output": None}

        if status == SKIPPED:
            # A skip is a deliberate verdict, not a flake -- retrying it just
            # burns the same time to reach the same conclusion.
            reason = _skip_reason(result_json)
            with _PRINT_LOCK:
                print(f"{Colors.WARNING}⊘ {label}: SKIPPED ({elapsed:.1f}s){Colors.ENDC}")
                if reason:
                    print(f"  {Colors.OKCYAN}{reason}{Colors.ENDC}")
            return {"status": SKIPPED, "passed": True, "retried": is_retry,
                    "output": None, "reason": reason}

        # Failed – if we still have retries left, decide whether retrying is
        # worth the time. Last run fired 41 retries and exactly one of them
        # went green (2.4% yield), because most failures are deterministic.
        if attempt < max_attempts:
            deterministic = _deterministic_failure_reason(result_json)
            if deterministic:
                with _PRINT_LOCK:
                    print(f"{Colors.FAIL}✗ {label}: FAILED – not retrying "
                          f"({deterministic}){Colors.ENDC}")
                break
            with _PRINT_LOCK:
                print(f"{Colors.WARNING}✗ {label}: FAILED – will retry automatically{Colors.ENDC}")

    elapsed = (datetime.now() - attempt_start).total_seconds()
    # Exhausted all attempts.
    # - In capture mode (parallel) we dump the transcript here so the user
    #   sees why it failed near the per-worker progress line.
    # - In live mode (serial) the transcript already scrolled past; we
    #   return it so main() can re-print it in the end-of-suite summary.
    # Only say "after retry" when one actually ran -- a deterministic failure
    # breaks out of the loop on the first attempt.
    did_retry = attempt > 1
    qualifier = "after retry, " if did_retry else ""
    with _PRINT_LOCK:
        if capture_output and last_output:
            print(f"\n{'='*60}")
            print(f"{Colors.FAIL}✗ {label}: FAILED ({qualifier}{elapsed:.1f}s){Colors.ENDC}")
            print(f"{'='*60}")
            print(last_output, end="" if last_output.endswith("\n") else "\n")
        else:
            print(f"{Colors.FAIL}✗ {label}: FAILED ({qualifier}{elapsed:.1f}s){Colors.ENDC}")
    return {"status": FAILED, "passed": False, "retried": did_retry,
            "output": last_output or None}

def main():
    # A full suite is usually piped to tee; print each verdict immediately.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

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
        default=1,
        metavar="N",
        help="Number of tests to run in parallel (default: 1, serial). "
             "Each worker spawns its own browser, so headed mode will open N windows."
    )
    parser.add_argument(
        "--adaptive",
        action="store_true",
        default=False,
        help="Replace blind wait_for_timeout sleeps with an adaptive settle() that "
             "returns as soon as the page is quiet, capped at the original sleep value. "
             "Measured 2.2x-3.8x faster with identical verdicts. See utils/wait_helper.py."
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

    if workers > 1:
        # MEASURED 2026-07-19 on the full 305-test suite: --workers 4 produced a
        # parallel efficiency of 0.91x (5.14h of test time in 5.65h of wall
        # clock) — i.e. NO speedup at all — while breaking 6 tests that pass
        # serially. Small batches do parallelise (the 7-test dehumidification
        # suite hit 3.3x), so the ceiling is a shared bottleneck at scale,
        # most likely staging serialising concurrent sessions.
        #
        # The correctness cost is real and reproducible: tests that select a
        # kanban card positionally (`nth(count - 1)` — "the last card in the
        # Offered column", ~24 files) pick up a sibling worker's project, and
        # the two CRM comment tests read each other's comments off the same
        # customer. Confirmed by re-running all 6 serially: every one passed.
        #
        # Until those tests select by their own project name, parallel mode
        # buys nothing and costs correctness. Left available deliberately —
        # it is the right tool once the tests are name-scoped.
        print(
            f"{Colors.WARNING}Warning: --workers {workers} is NOT currently safe for the "
            f"full suite.{Colors.ENDC}\n"
            f"  Measured speedup at 4 workers was 0.91x (no gain), and 6 tests that pass "
            f"serially failed:\n"
            f"    crm_customers_comments_set, project_active_functionality_set,\n"
            f"    project_ready_functionality_set, offer_sur_to_sud_no_copy,\n"
            f"    project_delivery_warmair_sur, project_offering_sales_set\n"
            f"  Cause: positional kanban selection (nth(count-1)) and two CRM tests "
            f"sharing one customer.\n"
            f"  Use --workers 1 for a trustworthy run."
        )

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

    def show_progress(completed):
        counts = {PASSED: 0, FAILED: 0, SKIPPED: 0}
        for item in completed:
            state = item.get("status") or (PASSED if item.get("passed") else FAILED)
            counts[state] += 1
        print(
            f"Progress: {len(completed)}/{total} | "
            f"passed {counts[PASSED]} | failed {counts[FAILED]} | "
            f"skipped {counts[SKIPPED]}"
        )

    if workers == 1 or not batch:
        # Serial path — stream child output live, preserving the original UX.
        results = []
        for idx, test_path in enumerate(batch, start=1):
            prefix = f"[{idx}/{total}] "
            outcome = run_test_file(
                test_path, args.headless, args.record_video, args.zoom, args.retries,
                capture_output=False, progress_prefix=prefix, adaptive=args.adaptive,
            )
            results.append({
                "test": test_path,
                "status": outcome.get("status"),
                "passed": outcome["passed"],
                "retried": outcome["retried"],
                "reason": outcome.get("reason"),
                "output": outcome.get("output"),
            })
            show_progress(results)
    else:
        # Parallel path — buffer per-test output so blocks stay coherent.
        results_by_path = {}

        def _run(idx, test_path):
            outcome = run_test_file(
                test_path, args.headless, args.record_video, args.zoom, args.retries,
                capture_output=True, progress_prefix=f"[{idx}/{total}] ", adaptive=args.adaptive,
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
                show_progress([
                    {"status": result["status"]}
                    for result in results_by_path.values()
                ])

        # Preserve suite ordering in the summary.
        results = [
            {
                "test": test_path,
                "status": results_by_path[test_path].get("status"),
                "passed": results_by_path[test_path]["passed"],
                "retried": results_by_path[test_path]["retried"],
                "reason": results_by_path[test_path].get("reason"),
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
            capture_output=(workers > 1), progress_prefix=f"[{idx}/{total}] ", adaptive=args.adaptive,
        )
        results.append({
            "test": test_path,
            "status": outcome.get("status"),
            "passed": outcome["passed"],
            "retried": outcome["retried"],
            "reason": outcome.get("reason"),
            "output": outcome.get("output"),
        })
        show_progress(results)
        reset_language_to_en(headless=True)
    
    end_time = datetime.now()
    duration = end_time - start_time
    
    # Skips are counted separately rather than folded into passes: a test that
    # declined to run because a tenant lacks the data it needs is a coverage
    # gap, and hiding it inside the green number makes that gap invisible.
    def _status_of(r):
        return r.get("status") or (PASSED if r["passed"] else FAILED)

    skipped = sum(1 for r in results if _status_of(r) == SKIPPED)
    passed = sum(1 for r in results if _status_of(r) == PASSED)
    failed = sum(1 for r in results if _status_of(r) == FAILED)
    retried = sum(1 for r in results if r["retried"])
    failed_names = [Path(r["test"]).name for r in results if _status_of(r) == FAILED]
    skipped_entries = [(Path(r["test"]).name, r.get("reason") or "")
                       for r in results if _status_of(r) == SKIPPED]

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
        state = _status_of(result)
        if state == SKIPPED:
            status = f"{Colors.WARNING}⊘ SKIPPED{Colors.ENDC}"
        elif state == PASSED and result["retried"]:
            status = f"{Colors.OKGREEN}✓ PASSED (on retry){Colors.ENDC}"
        elif state == PASSED:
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

    # 3b) Skips, with the reason each test gave — these are coverage gaps, so
    #     they get their own section rather than being buried in the roster.
    if skipped_entries:
        print(f"\n{Colors.BOLD}{Colors.WARNING}Skipped tests ({skipped}):{Colors.ENDC}")
        for name, reason in skipped_entries:
            print(f"  {Colors.WARNING}⊘{Colors.ENDC} {name}")
            if reason:
                print(f"      {reason}")

    print(f"\n{Colors.BOLD}Total:{Colors.ENDC} {len(results)} tests")
    print(f"{Colors.OKGREEN}Passed:{Colors.ENDC} {passed}")
    print(f"{Colors.FAIL}Failed:{Colors.ENDC} {failed}")
    if skipped:
        print(f"{Colors.WARNING}Skipped:{Colors.ENDC} {skipped}")
    if retried:
        print(f"{Colors.WARNING}Retried:{Colors.ENDC} {retried}")
    print(f"{Colors.BOLD}Duration:{Colors.ENDC} {duration}")
    print(f"{'='*60}")

    # 4) Final single-line tally — guaranteed to be the last thing on
    #    screen even when the terminal scrollback is short.
    skip_note = f", {skipped} skipped" if skipped else ""
    if failed == 0:
        tally = (f"{Colors.OKGREEN}{Colors.BOLD}RESULT: {passed}/{len(results)} passed"
                 f"{skip_note} in {duration}{Colors.ENDC}")
    else:
        tally = (f"{Colors.FAIL}{Colors.BOLD}RESULT: {passed} passed, {failed} failed"
                 f"{skip_note} ({len(results)} total) in {duration}{Colors.ENDC}")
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
        "skipped": skipped,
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
