"""Shared helpers for the SILO QA test channel.

Login, tenant switching and authenticated API access against staging, factored
out so each ticket verification script stays about the ticket.

Facts this encodes, learned the hard way:
  - The auth token lives in localStorage under 'token-staging', not 'token'.
  - The header IS 'Bearer <token>'. The token is a ~3.7KB JWT that grows when a
    tenant is selected, so read it fresh on every call rather than caching it;
    a token captured before the tenant switch 401s afterwards.
  - super_user lands on /superAdmin/config, not the dashboard.
  - Viewport must be 1920x1080 or right-hand buttons are clipped off-screen.
"""
import os
import sys
from pathlib import Path

# The agent's HOME can point at a profile sandbox, which makes Playwright look
# for browsers in the wrong cache and fail with "Executable doesn't exist".
# Pin it to the real user cache before importing playwright.
os.environ.setdefault(
    "PLAYWRIGHT_BROWSERS_PATH",
    "/Users/romanklym/Library/Caches/ms-playwright",
)

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.credentials import LOGIN_URL, load_role_credentials
from utils import auth_helper as A

BASE = "https://st.sutertechnologies.com"
TOKEN_KEY = "token-staging"


def new_page(pw, headless=True, video_dir=None, slow_mo=0):
    """Browser context at the mandatory 1920x1080.

    video_dir: pass a directory to RECORD THE WHOLE SESSION to webm. Roman
    requires screenshots AND video as proof for every verification, so prefer
    passing this on any script that produces a verdict. The file is only
    finalised when the context is closed, and its path is available as
    page.video.path() after ctx.close(), so always close the context before
    reporting the path.

    slow_mo: milliseconds between actions. A little slow_mo makes the recording
    readable by a human rather than a blur.
    """
    browser = pw.chromium.launch(headless=headless, slow_mo=slow_mo)
    kwargs = {"viewport": {"width": 1920, "height": 1080}}
    if video_dir:
        Path(video_dir).mkdir(parents=True, exist_ok=True)
        kwargs["record_video_dir"] = str(video_dir)
        kwargs["record_video_size"] = {"width": 1920, "height": 1080}
    ctx = browser.new_context(**kwargs)
    return browser, ctx, ctx.new_page()


def finish_video(page, ctx, browser, dest=None):
    """Close the context so the video is flushed, then optionally rename it.

    Playwright writes the webm with a random name and only finalises it on
    context close, so this must be called instead of a bare ctx.close().
    Returns the final path, or None when the context had no video.
    """
    vid = page.video
    ctx.close()
    browser.close()
    if not vid:
        return None
    src = Path(vid.path())
    if dest:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        src.replace(dest)
        return dest
    return src



def login(page, role="super_user"):
    email, password = load_role_credentials(role)
    A.goto_login(page, LOGIN_URL)
    A.assert_login_form(page)
    A.fill_credentials(page, email, password)
    A.click_login(page)
    A.assert_url_left_login(page)
    A.assert_logout_visible(page)
    page.wait_for_timeout(1500)
    return page


def switch_tenant(page, tenant, settle_ms=3000):
    """Pick a tenant from the sidebar switcher (SILO-2339) by alias.

    Delegates to auth_helper.select_tenant, which waits on POST /api/reLogin
    and on the switcher showing the new alias. settle_ms is kept for old
    callers and no longer used: there is no fixed sleep any more.
    """
    A.select_tenant(page, tenant)
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
    except Exception:
        pass


def api(page, path, method="GET", body=None):
    """Authenticated same-origin API call. Returns {status, json|text}."""
    return page.evaluate(
        """async ({path, method, body, tokenKey}) => {
            const raw = localStorage.getItem(tokenKey) || '';
            const token = raw.replace(/^"|"$/g, '');
            const opts = {method, headers: {'Authorization': 'Bearer ' + token,
                                            'Content-Type': 'application/json'}};
            if (body !== null && body !== undefined) opts.body = JSON.stringify(body);
            const r = await fetch(path, opts);
            const text = await r.text();
            let parsed = null;
            try { parsed = JSON.parse(text); } catch (e) {}
            return {status: r.status, json: parsed, text: parsed ? null : text.slice(0, 2000)};
        }""",
        {"path": path, "method": method, "body": body, "tokenKey": TOKEN_KEY},
    )


def company(page):
    """The signed-in tenant record, including its currency field. This is the
    signal SILO-2246's sep() and SILO-2233's currency label both key off."""
    res = api(page, "/api/company")
    return res
