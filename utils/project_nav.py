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
