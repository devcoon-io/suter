"""What happens after a time sheet is signed: the Documents dialog.

Source (origin/staging, read 2026-10-28):
- project-time-sheet.component.ts timeSheetDeliveryNote(): the signed PDF is uploaded to OwnCloud;
  on success the URL is stored on the time sheet (addSignedDocumentURLToTimeSheet ->
  signedDocumentLink) and only then the Documents dialog (timesheets-document) opens in 'view'
  state. On an upload error it does nothing (`if (err) true;`): no dialog, no message.
- timesheets-document.component.html: title "Documents", close button aria-label "close dialog",
  a link to the signed PDF and a "Send To Customer" button. Send e-mails the customer
  (sendSignedTimeSheetDocumentToCustomer), so tests close the dialog with its close button, the way
  a user who does not want to send it would.

OwnCloud on: the dialog must open (correct behaviour), show the signed PDF link, and the link must
be stored on the time sheet. OwnCloud off (config.feature_flags.OWNCLOUD_ENABLED False): no dialog
is the old KNOWN DEFECT (Largo, Q-20261026-2); callers record it.
"""

from __future__ import annotations

import re

from config.feature_flags import OWNCLOUD_ENABLED
from utils.project_nav import project_id_from_url
from utils.silo_qa import api

_TITLE = re.compile(r"^\s*(Documents|Dokumente)\s*$", re.I)


def documents_dialog(page):
    """The timesheets-document dialog: its title span reads Documents (EN) / Dokumente (DE)."""
    return page.locator("mat-dialog-container").filter(
        has=page.locator(".dialog-title span", has_text=_TITLE)).first

KNOWN_DEFECT_NO_DIALOG = ("KNOWN DEFECT: signing showed no Documents dialog and no error because the "
                          "failed OwnCloud upload is ignored; the signed PDF is lost (OwnCloud off on "
                          "staging)")


def _stored_links(page, project_id):
    body = api(page, f"/api/timeSheetsForProject/{project_id}").get("json") or []
    recs = body if isinstance(body, list) else (body.get("timeSheets") or body.get("records") or [])
    return [r.get("signedDocumentLink") for r in recs if isinstance(r, dict) and r.get("signedDocumentLink")]


def handle_signed_documents_dialog(page, project_id=None, timeout=45000, off_wait=5000):
    """Call right after the signature dialog's Ok.

    OwnCloud on: waits for the Documents dialog, checks the signed PDF link and the Send To Customer
    button, reads signedDocumentLink back from GET /api/timeSheetsForProject/<id>, closes the
    dialog with its close button (does NOT send), waits until it is gone. Raises RuntimeError when
    the dialog does not open or the link is not stored.
    Returns {"owncloud": True, "opened": True, "file": <link text>, "stored": <link>}.

    OwnCloud off: waits up to off_wait ms for a dialog; returns {"owncloud": False, "opened": bool}.
    If a dialog did open it is closed too, so the flow is not blocked.
    """
    dialog = documents_dialog(page)
    project_id = project_id or project_id_from_url(page.url)

    if not OWNCLOUD_ENABLED:
        try:
            dialog.wait_for(state="visible", timeout=off_wait)
            opened = True
        except Exception:  # noqa: BLE001
            opened = False
        if opened:
            _close(dialog)
        return {"owncloud": False, "opened": opened}

    try:
        dialog.wait_for(state="visible", timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            f"signing did not open the Documents dialog within {timeout // 1000}s although OwnCloud is "
            f"on (the signed PDF upload failed or was not stored)") from exc

    link = dialog.locator("a[href]").first
    link.wait_for(state="visible", timeout=10000)
    file_name = (link.inner_text() or "").strip()
    href = link.get_attribute("href") or ""
    if not file_name or not href:
        raise RuntimeError(f"Documents dialog shows no signed PDF link (text {file_name!r}, href {href!r})")
    send = dialog.locator("button").filter(has_text=re.compile(r"send to customer|an kunden", re.I)).first
    send.wait_for(state="visible", timeout=5000)

    stored = None
    if project_id:
        links = _stored_links(page, project_id)
        stored = next((l for l in links if l == href or l in href or href in l), None)
        if not stored:
            raise RuntimeError(f"Documents dialog links {href!r} but the time sheet has no matching "
                               f"signedDocumentLink (stored: {links})")

    _close(dialog)
    return {"owncloud": True, "opened": True, "file": file_name, "stored": stored}


def _close(dialog):
    dialog.locator('button[aria-label="close dialog"]').first.click()
    dialog.wait_for(state="hidden", timeout=10000)


def describe(result):
    if result.get("owncloud"):
        return (f"Documents dialog opened after signing with the signed PDF '{result.get('file')}' "
                f"(stored on the time sheet); closed it without sending")
    return KNOWN_DEFECT_NO_DIALOG if not result.get("opened") else (
        "Documents dialog opened after signing although OWNCLOUD_ENABLED is off - re-check the "
        "KNOWN DEFECT and the flag")
