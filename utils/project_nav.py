"""Open a project by its id instead of hunting for its card on the kanban board.

The board columns are paginated and filtered (Invoicing status, search box), and staging carries
hundreds of test projects, so a freshly moved card is often not rendered where a test looks.
The project page /projects/kanbanBoard/<id> is the same page a card click opens.
"""

import re

from utils.silo_qa import BASE, api

_ID = re.compile(r"/kanbanBoard/([0-9a-f]{24})")


def project_id_from_url(url):
    m = _ID.search(url or "")
    return m.group(1) if m else None


def project_status(page, pid):
    """The project's `status` from GET /api/project?id=<id> (e.g. offered, ordered, ready, active)."""
    res = api(page, f"/api/project?id={pid}")
    body = res.get("json") or {}
    return body.get("status")


def open_project_in_state(page, pid, state_label, timeout=45000):
    """Go to the project page and wait until its title shows "(<state_label>)", e.g. "Ordered".

    Raises with the observed title when the project is in another state, so a transition that
    did not happen fails here with a clear message instead of a card-not-found timeout.
    """
    page.goto(f"{BASE}/projects/kanbanBoard/{pid}", wait_until="domcontentloaded", timeout=40000)
    marker = f"({state_label})"
    try:
        page.wait_for_function(
            "m => document.body && document.body.innerText.includes(m)", arg=marker, timeout=timeout)
    except Exception as exc:
        title = ""
        try:
            title = page.locator("app-project-title, h1, h2, h3").first.inner_text(timeout=2000)
        except Exception:
            pass
        raise RuntimeError(
            f"project {pid} is not {marker} (title: {title!r}, api status: "
            f"{project_status(page, pid)!r})") from exc


TIME_SHEET_TAB = 'a[mat-tab-link]:has-text("Time Sheet"), a[mat-tab-link]:has-text("Arbeitsstunden")'

# The time sheet tab is loaded once its isLoading progress bar is gone (app-project-time-sheet
# renders <mat-progress-bar *ngIf="isLoading"> and then <div *ngIf="!isLoading">). The same
# subscribe sets project.locationTimeSheet ||= project.company.locations[0] just before
# isLoading=false, so "loaded" also means "Km from location" is filled whenever the tenant has a
# location. HAG has no company locations, so the select legitimately stays empty there; waiting
# for a filled select (2026-10-26 version) timed out on HAG for that reason.
_TIME_SHEET_LOADED_JS = """() => {
  const host = document.querySelector('app-project-time-sheet');
  return !!host && !host.querySelector(':scope > mat-progress-bar');
}"""

_KM_SELECT_VALUE_JS = """() => {
  const field = [...document.querySelectorAll('mat-form-field')].find(
      f => /Km from location|Km ab Standort|Km depuis/i.test(f.innerText || ''));
  const sel = field && field.querySelector('mat-select');
  return sel && !sel.classList.contains('mat-select-empty') ? (sel.innerText || '').trim() : '';
}"""


_CLIENT_ERRORS = {}


def _client_errors(page):
    """Console errors (not failed resource loads) and page errors seen on `page` so far."""
    key = id(page)
    if key not in _CLIENT_ERRORS:
        errors = []
        _CLIENT_ERRORS[key] = errors

        def _on_console(msg):
            if msg.type == "error" and "Failed to load resource" not in msg.text:
                errors.append(" ".join(msg.text.split())[:240])

        page.on("console", _on_console)
        page.on("pageerror", lambda err: errors.append("pageerror: " + " ".join(str(err).split())[:240]))
    return _CLIENT_ERRORS[key]


def open_time_sheet_tab(page, timeout=30000):
    """Open the project's Time Sheet tab and wait until its records have loaded.

    "Km from location" is only filled when GET /api/timeSheetsForProject/<id> answers
    (project.locationTimeSheet ||= company.locations[0]); acting before that saves a record
    without a location and reads an empty select (Largo, Q-20261026-3)."""
    # Client errors are collected for the whole page life, not per call: the caller retries this
    # step, and the crash that leaves the tab stuck happens on the FIRST click only.
    errors = _client_errors(page)
    tab = page.locator(TIME_SHEET_TAB).first
    tab.wait_for(state="visible", timeout=10000)
    ts_status = "no new request (tab already open?)"
    try:
        with page.expect_response(lambda r: "/timeSheetsForProject/" in r.url and r.request.method == "GET",
                                  timeout=timeout) as ts:
            tab.click()
        ts_status = f"GET timeSheetsForProject answered {ts.value.status}"
    except Exception:
        pass  # tab was already open, so no new request; the loaded check below still applies
    try:
        page.wait_for_function(_TIME_SHEET_LOADED_JS, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        # App race seen 2026-10-27/28 on HAG, HKU and SET, intermittent: project.component sets
        # project.company from zip(GET /api/company, getAllPeripherals()); when the time sheet
        # answers first, its subscribe reads project.company.locations of undefined, throws, and
        # the tab keeps its progress bar for good. Reported (Q-20261027-3), not worked around.
        hits = [e for e in errors if "locations" in e]
        if hits:
            raise RuntimeError(
                f"APP DEFECT: the project Time Sheet tab never finished loading (progress bar stays "
                f"up); client error: {hits[-1]}") from exc
        raise RuntimeError(
            f"the project Time Sheet tab never finished loading within {timeout // 1000}s (progress "
            f"bar stays up, {ts_status}); client errors: {errors[-3:] or 'none captured'}") from exc
    return page.evaluate(_KM_SELECT_VALUE_JS)
