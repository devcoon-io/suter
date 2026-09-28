"""Adaptive replacement for blind ``page.wait_for_timeout(...)`` sleeps.

Why this exists
---------------
The suite spends roughly half its wall-clock asleep. Measured on staging with
``scripts/measure_sleep.py``:

    test_crm_customers_followup_date_set   29.8 s wall,  25.4 s sleeping  (85%)
    test_weather_check_set                 78.4 s wall,  73.9 s sleeping  (94%)

Across the 324 tests in the ``all`` suite there are ~7,100 ``wait_for_timeout``
calls totalling ~2.9 h of unconditional sleep. Every one of them is a guess: a
number somebody picked because it was "usually enough" for Angular to settle.

The guess is wrong in both directions. When staging is quick the test still
pays the full 2000 ms. When staging is slow 2000 ms was never enough anyway,
which is why the suite still has flakes.

What this does
--------------
``settle(page, budget_ms)`` waits for the things the sleep was really waiting
for, and returns as soon as they are true:

  1. no in-flight XHR/fetch to the app API,
  2. Angular has no pending macrotask (rAF double-tick),
  3. no CDK overlay is mid-animation.

``budget_ms`` is the ORIGINAL sleep value and is retained as a hard ceiling, so
this can never wait longer than the code it replaces. If the page never goes
quiet the behaviour is byte-identical to the old blind sleep.

Deliberately NOT a blanket monkeypatch of ``Page.wait_for_timeout``
------------------------------------------------------------------
Some sleeps are not "wait for the app to settle" — they are "wait for a debounce
window to close" or "let an animation finish before screenshotting". Cutting
those short changes behaviour rather than just timing, and would manufacture
false passes. The opt-in ``install_adaptive_waits()`` therefore honours a floor
and skips very short sleeps entirely (<= FLOOR_MS), which is where debounces and
animation frames live.

Usage
-----
    from utils.wait_helper import settle
    settle(page, 2000)          # in place of page.wait_for_timeout(2000)

or, to speed up an existing test file without editing every call site:

    from utils.wait_helper import install_adaptive_waits
    install_adaptive_waits()    # once, before the test body runs
"""

from __future__ import annotations

import os
import time

# Sleeps at or below this are left completely alone: debounce timers, CSS
# transitions and deliberate "let it breathe" pauses live down here, and
# shortening them changes semantics rather than just cost.
FLOOR_MS = 500

# Poll interval while waiting for the page to go quiet.
_TICK_MS = 50

# How long the page must stay quiet before we believe it. A single quiet
# sample is not enough: Angular routinely has a one-tick gap between an XHR
# resolving and the next one starting, and returning inside that gap is
# exactly how a "settled" helper produces flakes the blind sleep did not have.
#
# 300 ms is measured, not guessed. On the SET kanban board the gap between the
# first batch of cards rendering and the "All" button appearing is ~200 ms. At
# _QUIET_MS = 150 the wait returned inside that gap, so the test saw 70 cards
# and no All button where a full-speed run sees 103 and clicks it. Both runs
# still PASSED, because that assertion is a range check -- the optimisation was
# silently changing what the test observed while the verdict stayed green.
# Measured on tests/dashboard_functionality/test_ongoing_projects_set.py:
#   150 ms -> 70 cards, All button missed   (7 s)   observation CHANGED
#   300 ms -> 103 cards, All button clicked (11 s)  matches baseline
#   500 ms -> 103 cards, All button clicked (13 s)  matches baseline
# 300 is the knee: identical observations to the 17 s baseline, still 1.5x.
_QUIET_MS = int(os.environ.get("SUTER_QUIET_MS", "300"))

_JS_IS_QUIET = """
() => {
  const w = window;
  if (w.__suterInflight === undefined) return null;   // probe not installed
  if (w.__suterInflight > 0) return false;
  if (document.readyState !== 'complete') return false;
  if (document.querySelector('.cdk-overlay-backdrop-showing.cdk-overlay-backdrop-animating')) return false;
  // An idle request counter is AMBIGUOUS: it means "everything finished" or
  // "nothing has started yet". After goto(wait_until='domcontentloaded') the
  // Angular bundle has not executed, so it has fired no XHR and the counter
  // reads a perfectly quiet 0 while the screen is still blank. Treating that
  // as settled is how the kanban board was read as 0 projects.
  // DOM stability disambiguates: a booting or rendering app mutates the DOM
  // continuously, a finished one does not.
  if (w.__suterLastMutation === undefined) return false;
  return (performance.now() - w.__suterLastMutation);
}
"""

# Counts in-flight XHR + fetch. Installed per-page, idempotent, and it only
# ever increments/decrements a counter -- it does not alter request behaviour.
_JS_INSTALL_PROBE = """
() => {
  if (window.__suterInflight !== undefined) return;
  window.__suterInflight = 0;

  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (...a) {
    this.__suterTracked = true;
    return origOpen.apply(this, a);
  };
  XMLHttpRequest.prototype.send = function (...a) {
    if (this.__suterTracked) {
      window.__suterInflight++;
      const done = () => {
        if (this.__suterCounted) return;
        this.__suterCounted = true;
        window.__suterInflight = Math.max(0, window.__suterInflight - 1);
      };
      this.addEventListener('loadend', done);
      this.addEventListener('error', done);
      this.addEventListener('abort', done);
    }
    return origSend.apply(this, a);
  };

  const origFetch = window.fetch;
  if (origFetch) {
    window.fetch = function (...a) {
      window.__suterInflight++;
      return origFetch.apply(this, a).finally(() => {
        window.__suterInflight = Math.max(0, window.__suterInflight - 1);
      });
    };
  }

  // DOM-mutation clock. Angular bootstrapping and rendering both churn the
  // DOM; a settled screen does not. This is what separates "the app finished"
  // from "the app has not started", which the request counter alone cannot do.
  window.__suterLastMutation = performance.now();
  const stamp = () => { window.__suterLastMutation = performance.now(); };
  const start = () => {
    if (!document.documentElement) return false;
    new MutationObserver(stamp).observe(document.documentElement, {
      childList: true, subtree: true, attributes: true, characterData: true,
    });
    return true;
  };
  if (!start()) {
    document.addEventListener('readystatechange', function once() {
      if (start()) document.removeEventListener('readystatechange', once);
    });
  }
}
"""

# Same probe, wrapped as an immediately-invoked function so it can be handed to
# ``add_init_script``. That API takes raw script source and runs it before any
# page script on every navigation, whereas ``evaluate`` takes an expression and
# is only reached once the test explicitly waits. Both forms are needed:
# init-script to arm new pages ahead of the app's boot requests, evaluate as a
# belt-and-braces re-arm inside the wait itself.
_JS_INSTALL_PROBE_INIT = "(" + _JS_INSTALL_PROBE.strip() + ")();"


def install_probe(page) -> bool:
    """Install the in-flight-request counter on this page. Safe to call often."""
    try:
        page.evaluate(_JS_INSTALL_PROBE)
        return True
    except Exception:
        # Mid-navigation, or the context is gone. The caller falls back to a
        # plain sleep, so a failure here costs correctness nothing.
        return False


def settle(page, budget_ms: int, floor_ms: int = FLOOR_MS) -> float:
    """Wait until the page is quiet, capped at ``budget_ms``.

    Returns the milliseconds actually spent, so callers can report savings.

    Never waits longer than ``budget_ms`` -- the value from the sleep being
    replaced -- so this is a strict improvement on the blind sleep it stands in
    for. Short sleeps (<= ``floor_ms``) are passed straight through untouched.
    """
    if budget_ms <= floor_ms:
        page.wait_for_timeout(budget_ms)
        return float(budget_ms)

    start = time.monotonic()
    deadline = start + budget_ms / 1000.0

    if not install_probe(page):
        page.wait_for_timeout(budget_ms)
        return float(budget_ms)

    quiet_since = None
    while time.monotonic() < deadline:
        try:
            quiet = page.evaluate(_JS_IS_QUIET)
        except Exception:
            # Navigation mid-poll: fall back to the remaining blind wait.
            remaining = max(0, (deadline - time.monotonic()) * 1000)
            if remaining:
                page.wait_for_timeout(int(remaining))
            return (time.monotonic() - start) * 1000

        if quiet is None:          # probe lost (navigation wiped it) -- reinstall
            install_probe(page)
            quiet = False

        now = time.monotonic()
        # ``quiet`` is False when work is in flight, otherwise the number of ms
        # since the last DOM mutation. Both the network and the DOM must have
        # been still for _QUIET_MS before we believe the page is done.
        if quiet is not False and quiet >= _QUIET_MS:
            if quiet_since is None:
                quiet_since = now
            elif (now - quiet_since) * 1000 >= _QUIET_MS:
                return (now - start) * 1000
        else:
            quiet_since = None

        page.wait_for_timeout(_TICK_MS)

    return (time.monotonic() - start) * 1000


def install_adaptive_waits(floor_ms: int = FLOOR_MS):
    """Route every ``page.wait_for_timeout(n)`` above ``floor_ms`` through ``settle``.

    Call once before running a test body. Returns a ``stats`` dict that is
    updated live: ``{"calls", "budget_ms", "actual_ms"}``.

    This is opt-in on purpose. It changes the timing of every wait in the
    process, so it belongs in the runner where that is a considered decision,
    not implicitly inside a helper somebody imports for one function.

    The in-flight probe is registered as an *init script* on every page and
    context, so it is live before the app's own JavaScript runs. Installing it
    lazily at the first wait is not good enough and silently manufactures false
    results: the requests fired during page boot start before the counter
    exists, so the counter reads 0, the page is declared quiet, and the wait
    returns while the screen is still empty. That is how
    ``test_ongoing_projects_set`` read a 0-project kanban board and failed
    against a dashboard count of 57.
    """
    from playwright.sync_api import Page, Browser, BrowserContext

    if getattr(Page, "_suter_adaptive", False):
        return Page._suter_stats  # already installed

    original = Page.wait_for_timeout
    stats = {"calls": 0, "budget_ms": 0.0, "actual_ms": 0.0}

    # --- probe pre-installation -------------------------------------------
    # add_init_script runs on every navigation, in every frame, before any
    # page script. That is the only placement where the counter observes the
    # app's boot-time requests.
    def _arm(target):
        try:
            target.add_init_script(_JS_INSTALL_PROBE_INIT)
        except Exception:
            pass
        return target

    _orig_new_context = Browser.new_context
    _orig_browser_new_page = Browser.new_page
    _orig_context_new_page = BrowserContext.new_page

    def _new_context(self, *a, **kw):
        return _arm(_orig_new_context(self, *a, **kw))

    def _browser_new_page(self, *a, **kw):
        return _arm(_orig_browser_new_page(self, *a, **kw))

    def _context_new_page(self, *a, **kw):
        return _arm(_orig_context_new_page(self, *a, **kw))

    Browser.new_context = _new_context
    Browser.new_page = _browser_new_page
    BrowserContext.new_page = _context_new_page

    def patched(self, timeout):
        if timeout <= floor_ms:
            return original(self, timeout)
        start = time.monotonic()
        deadline = start + timeout / 1000.0

        try:
            self.evaluate(_JS_INSTALL_PROBE)
        except Exception:
            return original(self, timeout)

        quiet_since = None
        while time.monotonic() < deadline:
            try:
                quiet = self.evaluate(_JS_IS_QUIET)
            except Exception:
                remaining = max(0, (deadline - time.monotonic()) * 1000)
                if remaining:
                    original(self, int(remaining))
                break

            if quiet is None:
                # The probe was never armed on this page (it predates the
                # hook, e.g. a page created before install). We cannot know
                # what is in flight, so honour the original sleep in full
                # rather than guess the page is idle.
                try:
                    self.evaluate(_JS_INSTALL_PROBE)
                except Exception:
                    pass
                remaining = max(0, (deadline - time.monotonic()) * 1000)
                if remaining:
                    original(self, int(remaining))
                break

            now = time.monotonic()
            # See settle(): quiet is False, or ms since the last DOM mutation.
            if quiet is not False and quiet >= _QUIET_MS:
                if quiet_since is None:
                    quiet_since = now
                elif (now - quiet_since) * 1000 >= _QUIET_MS:
                    break
            else:
                quiet_since = None
            original(self, _TICK_MS)

        spent = (time.monotonic() - start) * 1000
        stats["calls"] += 1
        stats["budget_ms"] += timeout
        stats["actual_ms"] += spent
        return None

    Page.wait_for_timeout = patched
    Page._suter_adaptive = True
    Page._suter_stats = stats
    return stats
