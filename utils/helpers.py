"""Shared test infrastructure: TestSession context manager + step recorder.

Adopts the pharma-style single-context test lifecycle but adapted for Suter's
Angular login form (`formcontrolname="username"` / `formcontrolname="password"`,
single-step submit, `mat-icon[svgicon="logout"]` post-login marker).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path


def _env_int(name, default):
    """Read a non-negative int from the environment, ignoring junk values."""
    try:
        value = int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default
    return value if value >= 0 else default


# Cosmetic settle pause before each step screenshot. See record_step().
_STEP_SETTLE_MS = _env_int("SUTER_STEP_SETTLE_MS", 250)


# ─────────────────────────────────────────────────────────────────────────────
# Filesystem + timing utilities
# ─────────────────────────────────────────────────────────────────────────────


def slugify(value):
    value = str(value).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "step"


def get_timestamp():
    return datetime.now(UTC).strftime("%d_%m_%Y_%H_%M_%S")


def retry_step(func, max_attempts=3, wait_seconds=10):
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as exc:
            last_error = exc
            if attempt < max_attempts:
                time.sleep(wait_seconds)
            continue
    raise last_error


# ─────────────────────────────────────────────────────────────────────────────
# Browser launch / video pipeline
# ─────────────────────────────────────────────────────────────────────────────


def launch_browser(playwright, headless: bool):
    """Launch Chromium at a full 1920x1080.

    --start-maximized only applies in headed mode; headless Chromium otherwise
    falls back to an 800x600 window, which cramps the app enough that
    right-hand action buttons render off-screen and clicks land as hovers.
    That produced a long tail of failures that looked like selector bugs but
    were pure layout. --window-size pins the headless window, and
    build_context_options pins the viewport to match.
    """
    # Opt-in adaptive waits (SUTER_ADAPTIVE_WAITS=1, set by run_suite --adaptive).
    # Installed here because every test funnels through launch_browser, so no
    # test file needs editing. It is a no-op unless the env var is set.
    if os.environ.get("SUTER_ADAPTIVE_WAITS") == "1":
        try:
            from utils.wait_helper import install_adaptive_waits
            install_adaptive_waits()
        except Exception as exc:  # noqa: BLE001
            print(f"[adaptive] not installed: {exc}")

    return playwright.chromium.launch(
        headless=headless,
        args=["--start-maximized", "--window-size=1920,1080"],
    )


def build_context_options(record_video: bool = False, video_dir=None, browser=None):
    """new_context kwargs that let Playwright use the actual OS window size."""
    options = {"viewport": {"width": 1920, "height": 1080}, "timezone_id": "Europe/Zurich"}
    if record_video and video_dir is not None:
        options["record_video_dir"] = str(video_dir)
        if browser is not None:
            size = _probe_window_size(browser)
            if size is not None:
                options["record_video_size"] = size
    return options


def _probe_window_size(browser):
    try:
        probe_ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
        try:
            probe_page = probe_ctx.new_page()
            dims = probe_page.evaluate(
                "() => ({w: window.innerWidth, h: window.innerHeight})"
            )
            width = int(dims["w"])
            height = int(dims["h"])
            if width > 0 and height > 0:
                return {"width": width, "height": height}
        finally:
            probe_ctx.close()
    except Exception as exc:
        print(f"Window size probe failed, using Playwright default: {exc}")
    return None


def finalize_recording(context, browser, video_dir, overall_status):
    """Close the context+browser; convert video on fail, discard on pass."""
    context.close()
    if video_dir is not None:
        videos = list(Path(video_dir).glob("*.webm"))
        for v in videos:
            if overall_status == "fail":
                convert_video_to_mp4(v)
            else:
                v.unlink(missing_ok=True)
    browser.close()


def convert_video_to_mp4(webm_path):
    """Convert a Playwright .webm to seekable .mp4 (H.264) via ffmpeg."""
    webm_path = Path(webm_path)
    if not webm_path.exists():
        return str(webm_path)

    mp4_path = webm_path.with_suffix(".mp4")
    if not shutil.which("ffmpeg"):
        print("ffmpeg not found - skipping video conversion")
        return str(webm_path)

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(webm_path),
                "-filter:v", "setpts=0.5*PTS",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-movflags", "+faststart",
                "-an",
                "-loglevel", "error",
                str(mp4_path),
            ],
            check=True,
            timeout=120,
        )
        webm_path.unlink()
        print(f"Video converted: {mp4_path.name}")
        return str(mp4_path)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        print(f"Video conversion failed: {exc}")
        if mp4_path.exists():
            mp4_path.unlink()
        return str(webm_path)


# ─────────────────────────────────────────────────────────────────────────────
# Step recorder + results writer
# ─────────────────────────────────────────────────────────────────────────────


def record_step(results, name, status, page=None, details=None, screenshot_dir=None):
    """Append a step entry to results and (optionally) screenshot the page.

    Screenshot dir resolution:
      1. Explicit `screenshot_dir` arg.
      2. `page._test_screenshot_dir` (set by TestSession).
      3. No screenshot.
    """
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details

    if page is not None:
        target_dir = screenshot_dir or getattr(page, "_test_screenshot_dir", None)
        if target_dir is not None:
            target_dir = Path(target_dir)
            target_dir.mkdir(parents=True, exist_ok=True)
            screenshot_name = f"{len(results) + 1:02d}-{slugify(name)}.jpeg"
            screenshot_path = target_dir / screenshot_name
            # Brief settle pause before capturing — the SUT often finishes
            # navigation / animation / async data fetch a tick after the
            # logical assertion passes, so a short pause keeps screenshots
            # consistent with what a human reviewer would see.
            #
            # This is cosmetic: no assertion depends on it. It used to be a
            # flat 1000ms, which across ~7,800 record_step call sites was over
            # an hour of pure sleep per full-suite run. We now wait for the
            # document to settle (usually instant) and cap the extra pause,
            # tunable via SUTER_STEP_SETTLE_MS — set it back to 1000 if a
            # screenshot catches a mid-animation frame you care about.
            try:
                page.wait_for_load_state("domcontentloaded", timeout=_STEP_SETTLE_MS)
            except Exception:
                pass
            try:
                page.wait_for_timeout(_STEP_SETTLE_MS)
            except Exception:
                pass
            try:
                page.screenshot(
                    path=str(screenshot_path),
                    full_page=False,
                    type="jpeg",
                    quality=50,
                )
                entry["screenshot"] = str(screenshot_path)
            except Exception as exc:
                entry["screenshot_error"] = str(exc)

    results.append(entry)


def overall_status(results):
    return "fail" if any(r["status"] == "fail" for r in results) else "pass"


def finalize_results(results, test_metadata, test_start_time, results_path):
    test_end_time = datetime.now(UTC)
    duration_seconds = (test_end_time - test_start_time).total_seconds()
    hours = int(duration_seconds // 3600)
    minutes = int((duration_seconds % 3600) // 60)
    seconds = int(duration_seconds % 60)
    test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
    test_metadata["overall_status"] = overall_status(results)

    results_path = Path(results_path)
    results_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {**test_metadata, "steps": results}
    results_path.write_text(json.dumps(payload, indent=2))


# ─────────────────────────────────────────────────────────────────────────────
# Test metadata + artifact directory setup
# ─────────────────────────────────────────────────────────────────────────────


def setup_artifact_dirs(test_slug, artifacts_root):
    """Wipe + recreate <artifacts_root>/<test_slug>/{screenshots,}.

    Returns (artifact_dir, screenshot_dir, results_path).
    """
    artifact_dir = Path(artifacts_root) / test_slug
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    screenshot_dir = artifact_dir / "screenshots"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    results_path = artifact_dir / f"{test_slug}.json"
    return artifact_dir, screenshot_dir, results_path


def build_test_metadata(
    test_name,
    test_description,
    test_group,
    test_file,
    started_at,
    environment,
    jira_link="",
):
    from utils.test_case_id import get_test_case_id

    return {
        "test_name": test_name,
        "test_description": test_description,
        "test_group": test_group,
        "test_case_id": get_test_case_id(test_file),
        "started_at": started_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "environment": environment,
        "jira_link": jira_link,
    }


def print_test_summary(test_name, environment, results):
    status = overall_status(results)
    print(f"\n{'=' * 60}")
    print(f"Test: {test_name}")
    print(f"Environment: {environment}")
    print(f"Result: {status.upper()}")
    print(f"{'=' * 60}\n")


def parse_test_args(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--record-video", action="store_true", default=False)
    return parser.parse_args()


# ─────────────────────────────────────────────────────────────────────────────
# Suter-specific login primitives — single-step Angular form
# ─────────────────────────────────────────────────────────────────────────────


EMAIL_INPUT = 'input[formcontrolname="username"]'
PASSWORD_INPUT = 'input[formcontrolname="password"]'
LOGIN_BUTTON = 'button[type="submit"]:has-text("login")'
LOGOUT_ICON = 'mat-icon[svgicon="logout"]'


def login(page, email, password, login_url=None):
    """Submit the Suter login form. Both fields are visible on one screen."""
    if login_url is not None:
        page.goto(login_url, wait_until="domcontentloaded", timeout=15000)

    email_input = page.locator(EMAIL_INPUT).first
    email_input.wait_for(state="visible", timeout=10000)
    email_input.fill(email)

    password_input = page.locator(PASSWORD_INPUT).first
    password_input.wait_for(state="visible", timeout=5000)
    password_input.fill(password)

    btn = page.locator(LOGIN_BUTTON).first
    btn.wait_for(state="visible", timeout=5000)
    btn.click()
    page.wait_for_timeout(1000)


def wait_for_logged_in(page, timeout=15000):
    """Confirm authenticated state: URL has left /login and logout icon shows."""
    page.wait_for_url(lambda url: "login" not in url.lower(), timeout=timeout)
    page.locator(LOGOUT_ICON).first.wait_for(state="visible", timeout=timeout)


def logout(page):
    """Click the toolbar logout icon and wait for /login redirect."""
    logout_btn = page.locator(LOGOUT_ICON).first
    logout_btn.wait_for(state="visible", timeout=10000)
    logout_btn.click()
    page.wait_for_url(lambda url: "login" in url.lower(), timeout=10000)


# ─────────────────────────────────────────────────────────────────────────────
# TestSession context manager
# ─────────────────────────────────────────────────────────────────────────────


class TestSession:
    """Single-context test lifecycle wrapper.

    Usage:
        with TestSession(test_slug, test_name, test_description, test_group,
                         __file__, headless=headless, record_video=record_video) as s:
            login(s.page, EMAIL, PASSWORD, login_url=LOGIN_URL)
            wait_for_logged_in(s.page)
            s.step("Logged in", "pass")

    On exit:
      - finalizes results JSON (writes duration + overall_status)
      - converts a recorded video on fail / discards on pass
      - closes context and browser
      - prints a short test summary banner
    """

    def __init__(
        self,
        test_slug,
        test_name,
        test_description,
        test_group,
        test_file,
        *,
        headless=True,
        record_video=False,
        environment=None,
        artifacts_root=None,
        permissions=None,
        login_url=None,
        jira_link="",
    ):
        from config.credentials import LOGIN_URL, ARTIFACTS_DIR

        self.test_slug = test_slug
        self.test_name = test_name
        self.test_description = test_description
        self.test_group = test_group
        self.test_file = test_file
        self.headless = headless
        self.record_video = record_video
        self.permissions = permissions
        self.login_url = login_url or LOGIN_URL
        self.environment = environment or self.login_url
        self.jira_link = jira_link

        artifacts_root = Path(artifacts_root) if artifacts_root else Path(ARTIFACTS_DIR)
        self.artifact_dir, self.screenshot_dir, self.results_path = setup_artifact_dirs(
            test_slug, artifacts_root
        )
        self.video_dir = None
        if self.record_video:
            self.video_dir = self.artifact_dir / "videos"
            self.video_dir.mkdir(parents=True, exist_ok=True)

        self.results = []
        self.test_start_time = None
        self.test_metadata = None
        self._playwright_cm = None
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    def __enter__(self):
        from playwright.sync_api import sync_playwright

        self.test_start_time = datetime.now(UTC)
        self.test_metadata = build_test_metadata(
            self.test_name,
            self.test_description,
            self.test_group,
            self.test_file,
            self.test_start_time,
            self.environment,
            jira_link=self.jira_link,
        )

        self._playwright_cm = sync_playwright()
        self.playwright = self._playwright_cm.__enter__()
        self.browser = launch_browser(self.playwright, self.headless)

        context_options = build_context_options(
            self.record_video, self.video_dir, browser=self.browser
        )
        if self.permissions:
            context_options["permissions"] = list(self.permissions)
        self.context = self.browser.new_context(**context_options)
        # Hard rule: tests never reach production. Abort any request to it at
        # the network layer, whatever the page or a redirect tries to load.
        self.context.route("**://bt.sutertechnologies.com/**", lambda route: route.abort())
        self.page = self.context.new_page()
        # Tag the page so record_step finds the screenshot dir without
        # the test having to pass it on every call.
        self.page._test_screenshot_dir = self.screenshot_dir
        return self

    def step(self, name, status, details=None, page=None):
        record_step(
            self.results,
            name,
            status,
            page if page is not None else self.page,
            details=details,
            screenshot_dir=self.screenshot_dir,
        )

    def fail_step(self, name, exc, page=None):
        self.step(name, "fail", details=str(exc), page=page)

    def __exit__(self, exc_type, exc, tb):
        try:
            finalize_results(
                self.results,
                self.test_metadata,
                self.test_start_time,
                self.results_path,
            )
        except Exception as finalize_exc:
            print(f"finalize_results failed: {finalize_exc}")

        try:
            finalize_recording(
                self.context,
                self.browser,
                self.video_dir,
                self.test_metadata.get("overall_status", "pass"),
            )
        except Exception as recording_exc:
            print(f"finalize_recording failed: {recording_exc}")

        try:
            if self._playwright_cm is not None:
                self._playwright_cm.__exit__(exc_type, exc, tb)
        finally:
            print_test_summary(self.test_name, self.environment, self.results)
        return False
