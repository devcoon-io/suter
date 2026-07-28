#!/usr/bin/env python3
"""Delete every kanban-board project across all tenants on staging.

Same flow as ``cleanup_projects.py`` (Invoicing -> Active -> Ready -> Ordered ->
Offered), with three differences:

* it runs unattended over every tenant instead of prompting for one;
* it collects project ids from the card hrefs once per pass and then navigates
  straight to ``/projects/kanbanBoard/<id>``, instead of re-rendering the whole
  board after each deletion (the board has hundreds of cards, so that re-render
  was the dominant cost);
* when a project refuses to delete because equipment is still attached
  ("Equipment still associated"), it strips the assigned material off the
  project and retries, rather than skipping the project.

Material removal happens in the project's edit view -> Devices tab, where the
gantt tree nests project (level 1) -> equipment type (level 2) -> slot
(level 3) -> assigned physical device (level 4). Each row carries a ``cancel``
icon; we clear them deepest-first, then Save.

Tenants are processed in parallel, one process each (Playwright's sync API is
not thread-safe, so processes rather than threads).

Usage:
    python cleanup_projects_all.py                      # all tenants
    python cleanup_projects_all.py --tenants SET,HKU    # a subset
    python cleanup_projects_all.py --limit 5 --dry-run  # rehearse
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

from playwright.sync_api import sync_playwright

from config.credentials import LOGIN_URL, EMAIL, PASSWORD

BASE = LOGIN_URL.rsplit("/login", 1)[0]
KANBAN_URL = f"{BASE}/projects/kanbanBoard"

ALL_TENANTS = ["SET", "SUR", "SUD", "HAG", "HKU", "E4R", "EBR", "DIV"]

# Invoicing first and Offered last, matching cleanup_projects.py. Active is not
# deletable in place — it moves back to Ready, which the later Ready pass then
# clears, so Active must come before Ready.
COLUMNS_ORDER = ["Invoicing", "Active", "Ready", "Ordered", "Offered"]

PROJECT_HREF = re.compile(r"^/projects/kanbanBoard/([0-9a-f]{24})$")

SNACK = ('simple-snack-bar, .mat-snack-bar-container, '
         '.mat-mdc-snack-bar-label, snack-bar-container')
DELETE_BUTTON = ('button[mat-mini-fab][color="warn"]:'
                 'has(mat-icon:has-text("clear"))')
BACK_BUTTON = ('button[mat-raised-button][color="primary"]:'
               'has(mat-icon:has-text("arrow_left"))')

# Toast text (en.json: project.toast.someEquipmentLeftOnTheObject) shown when a
# project still has equipment attached.
EQUIPMENT_TOAST = "equipment still associated"

REPORT_DIR = Path(__file__).parent / "docs" / "artifacts" / "cleanup"


def log(tenant, msg):
    print(f"[{datetime.now():%H:%M:%S}] {tenant:<4} {msg}", flush=True)


# ── session ────────────────────────────────────────────────────────────────

def login(page):
    page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
    page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
    page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
    page.locator('button[type="submit"]').first.click()
    page.wait_for_url(lambda u: "login" not in u.lower(), timeout=30000)
    page.wait_for_timeout(2000)


def select_tenant(page, tenant):
    """Pick `tenant` in the toolbar dropdown. Returns False if it isn't offered."""
    trigger = page.locator('mat-form-field.navigation-company-select mat-select').first
    trigger.wait_for(state="visible", timeout=15000)
    trigger.click()
    page.wait_for_timeout(600)
    options = page.locator("mat-option")
    options.first.wait_for(state="visible", timeout=10000)
    for i in range(options.count()):
        if tenant.lower() in options.nth(i).inner_text().strip().lower():
            options.nth(i).click()
            page.wait_for_timeout(2500)
            return True
    page.keyboard.press("Escape")
    return False


def open_column(page, column):
    """Load the board and expand `column` via its 'All' button. Returns the wrap locator."""
    page.goto(KANBAN_URL, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3500)
    title = page.locator(f'.kanbanBoard-block-wrap-title:has-text("{column}")').first
    if title.count() == 0:
        return None
    wrap = title.locator(
        'xpath=ancestor::div[contains(@class, "kanbanBoard-block-wrap")]').first
    all_button = wrap.locator('button:has-text("All")').first
    if all_button.count() > 0:
        all_button.click()
        page.wait_for_timeout(2500)
    return wrap


def collect_ids(page, column):
    """Project ids in `column`, read off the card hrefs.

    Active cards also carry device sub-links (``/projects/kanbanBoard/devices...``),
    so only well-formed 24-hex object ids are kept.
    """
    wrap = open_column(page, column)
    if wrap is None:
        return []
    hrefs = wrap.locator('.kanbanBoard-block-wrap-content.ng-star-inserted a').evaluate_all(
        "els => els.map(e => e.getAttribute('href'))")
    ids, seen = [], set()
    for href in hrefs or []:
        match = PROJECT_HREF.match(href or "")
        if match and match.group(1) not in seen:
            seen.add(match.group(1))
            ids.append(match.group(1))
    return ids


# ── deletion ───────────────────────────────────────────────────────────────

def confirm_dialog(page):
    """Fill and confirm whichever removal dialog this column uses.

    Offered has Reason/Won-by selects, Invoicing shows the checklist guard with
    pseudo-checkboxes and an 'Archived' button, Ready/Ordered are a plain
    'Are you sure?'. Returns False when no confirm button was found.
    """
    dialog = page.locator('mat-dialog-container').first
    if dialog.count() == 0:
        return False


    for control in ("reason", "wonBy"):
        select = page.locator(f'mat-select[formcontrolname="{control}"]').first
        if select.count() > 0:
            select.click()
            page.wait_for_timeout(700)
            option = page.locator("mat-option").first
            option.wait_for(state="visible", timeout=5000)
            option.click()
            page.wait_for_timeout(700)

    # Guard checklist — scoped to the dialog so open select overlays can't match.
    checkboxes = dialog.locator('mat-pseudo-checkbox')
    for i in range(checkboxes.count()):
        try:
            checkboxes.nth(i).click()
            page.wait_for_timeout(300)
        except Exception:
            pass

    for label in ("Archived", "ok", "Ok"):
        button = dialog.locator(
            f'button[mat-flat-button][color="primary"]:has-text("{label}")').first
        if button.count() > 0:
            button.click(force=True)
            return True
    return False


def watch_outcome(page, project_id, timeout_s=10):
    """After confirming, wait for either navigation away (done) or a toast (blocked).

    Toasts auto-dismiss after a few seconds, so poll rather than reading once.
    """
    toasts = []
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            bars = page.locator(SNACK)
            for i in range(bars.count()):
                text = bars.nth(i).inner_text().strip().replace("\n", " | ")
                if text and text not in toasts:
                    toasts.append(text)
        except Exception:
            pass
        if project_id not in page.url:
            return True, toasts
        page.wait_for_timeout(250)
    return project_id not in page.url, toasts


def open_project(page, project_id):
    page.goto(f"{BASE}/projects/kanbanBoard/{project_id}?navItem=overview",
              wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2500)


def run_state_change(page, project_id, button_selector, missing_marker):
    """Click a state-change button and report the outcome. -> (ok, toasts).

    Two shapes are possible. Normally a confirmation dialog opens and we fill
    and accept it. But when the server refuses the transition — most often
    "Equipment still associated" — no dialog opens at all and the app raises a
    warning snackbar instead, so the toast is the only signal we get.
    """
    button = page.locator(button_selector).first
    if button.count() == 0:
        return False, [missing_marker]
    button.click()
    page.wait_for_timeout(1800)

    if page.locator('mat-dialog-container').first.count() == 0:
        # No dialog — read the warning toast before it auto-dismisses.
        ok, toasts = watch_outcome(page, project_id, timeout_s=6)
        return ok, toasts or ["no-dialog"]

    if not confirm_dialog(page):
        return False, ["no-confirm-button"]
    return watch_outcome(page, project_id)


def delete_project(page, project_id):
    """Run the removal flow on an already-open project. -> (ok, toasts)."""
    return run_state_change(page, project_id, DELETE_BUTTON, "no-delete-button")


def move_active_to_ready(page, project_id):
    """Active projects can't be deleted in place — send them back a stage."""
    return run_state_change(page, project_id, BACK_BUTTON, "no-back-button")


# ── material removal ───────────────────────────────────────────────────────

def return_delivered_material(page, project_id, tenant):
    """Book back material still sitting on the object.

    "Equipment still associated" is about material *delivered to the site*, not
    the project's equipment plan — the Material List shows it under "Materials
    currently used in the project". The reply/return button opens a form whose
    dates and quantities are pre-filled; only Responsible and Storage are
    missing, and Save stays disabled until both are set.
    """
    page.goto(f"{BASE}/projects/kanbanBoard/{project_id}?navItem=materialList",
              wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3000)

    # A return drafted on an earlier attempt may still be sitting unconfirmed —
    # finish that before drafting another one.
    if page.locator('button:has-text("confirm"):not([disabled])').first.count() > 0:
        finalise_material_proposal(page)
        log(tenant, f"    {project_id}: confirmed a pending material proposal")
        return True

    reply = page.locator('button:has(mat-icon:has-text("reply"))').first
    if reply.count() == 0:
        return False
    try:
        reply.click()
        page.wait_for_timeout(3000)
    except Exception as exc:
        log(tenant, f"    {project_id}: return button click failed: {exc}")
        return False

    dialog = page.locator('mat-dialog-container').first
    if dialog.count() == 0:
        return False

    for control in ("employee", "storage"):
        select = dialog.locator(f'mat-select[formcontrolname="{control}"]').first
        if select.count() == 0:
            continue
        try:
            select.click()
            page.wait_for_timeout(800)
            option = page.locator("mat-option").first
            option.wait_for(state="visible", timeout=5000)
            option.click()
            page.wait_for_timeout(800)
        except Exception as exc:
            log(tenant, f"    {project_id}: could not set {control}: {exc}")
            page.keyboard.press("Escape")
            return False

    save = dialog.locator('button:has-text("Save")').first
    if save.count() == 0:
        return False
    for _ in range(10):
        if save.get_attribute("disabled") is None:
            break
        page.wait_for_timeout(500)
    if save.get_attribute("disabled") is not None:
        log(tenant, f"    {project_id}: return form stayed invalid, Save disabled")
        page.keyboard.press("Escape")
        return False

    save.click(force=True)
    page.wait_for_timeout(3500)

    # Saving only drafts the return — it stays a proposal carrying a Confirm
    # button, and the material stays on the object until it is confirmed and
    # approved. Same Confirm -> Save -> Approve sequence the delivery flow uses.
    finalise_material_proposal(page)
    log(tenant, f"    {project_id}: booked delivered material back to storage")
    return True


def finalise_material_proposal(page):
    """Push a drafted Material List proposal through Confirm -> Save -> Approve.

    Each step is best-effort: which buttons appear depends on how far the
    proposal already got, and a missing one just means that step is done.
    """
    for _ in range(3):
        acted = False
        for label in ("confirm", "save", "approve"):
            button = page.locator(
                f'button:has-text("{label}"):not([disabled])').first
            if button.count() == 0:
                continue
            try:
                button.click(timeout=5000)
                page.wait_for_timeout(2500)
                acted = True
            except Exception:
                continue
        if not acted:
            break


def remove_material(page, project_id, tenant):
    """Strip assigned equipment so the project becomes deletable.

    Two separate associations can block a transition, so clear both: material
    delivered to the object (returned via the Material List) and the project's
    own equipment plan (the Devices tab gantt tree).
    """
    returned = return_delivered_material(page, project_id, tenant)

    open_project(page, project_id)

    edit = page.locator('button:has(mat-icon:has-text("edit"))').first
    if edit.count() == 0:
        log(tenant, f"    {project_id}: no edit button, cannot strip equipment plan")
        return returned
    try:
        edit.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        edit.click()
        page.wait_for_timeout(3000)
    except Exception as exc:
        log(tenant, f"    {project_id}: edit click failed: {exc}")
        return returned

    devices_tab = page.locator('a[mat-tab-link]:has-text("Devices")').first
    if devices_tab.count() == 0:
        log(tenant, f"    {project_id}: no Devices tab")
        return returned
    devices_tab.click()
    page.wait_for_timeout(3500)

    removed = 0
    for level in (4, 3, 2):
        # Each cancel collapses a row, so re-query instead of iterating a stale list.
        for _ in range(40):
            nodes = page.locator(f'mat-tree-node[aria-level="{level}"]')
            if nodes.count() == 0:
                break
            icon = nodes.first.locator('mat-icon.active-icon').first
            if icon.count() == 0:
                break
            try:
                icon.scroll_into_view_if_needed()
                icon.click()
                page.wait_for_timeout(900)
            except Exception:
                break
            dialog = page.locator('mat-dialog-container').first
            if dialog.count() > 0:
                ok = dialog.locator('button:has-text("Ok"), button:has-text("ok")').first
                if ok.count() > 0:
                    ok.click(force=True)
                    page.wait_for_timeout(800)
            removed += 1

    save = page.locator('button[mat-flat-button]:has-text("save")').first
    if save.count() == 0:
        save = page.locator('button:has-text("Save")').first
    if save.count() > 0:
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(600)
        save.click(force=True)
        page.wait_for_timeout(3500)
    if removed:
        log(tenant, f"    {project_id}: stripped {removed} equipment row(s)")
    return returned or removed > 0


# ── per-project / per-column drivers ───────────────────────────────────────

def process_project(page, project_id, column, tenant, dry_run):
    """-> 'done' | 'stuck' | 'skipped'."""
    open_project(page, project_id)

    if dry_run:
        has_delete = page.locator(DELETE_BUTTON).first.count() > 0
        has_back = page.locator(BACK_BUTTON).first.count() > 0
        log(tenant, f"    {project_id}: dry-run (delete={has_delete} back={has_back})")
        return "skipped"

    if column == "Active":
        ok, toasts = move_active_to_ready(page, project_id)
        if ok:
            return "done"
        log(tenant, f"    {project_id}: move-to-Ready blocked {toasts}")
    else:
        ok, toasts = delete_project(page, project_id)
        if ok:
            return "done"
        log(tenant, f"    {project_id}: blocked {toasts}")

    # Equipment still attached (or any other block) — strip material and retry.
    # A missing action button means the project isn't in a removable shape at
    # all, so stripping material can't help. Every other block — above all the
    # "Equipment still associated" warning — is worth a material-removal retry.
    blocked_text = " ".join(toasts).lower()
    if any(marker in blocked_text for marker in ("no-delete-button", "no-back-button")):
        return "stuck"

    if remove_material(page, project_id, tenant):
        open_project(page, project_id)
        if column == "Active":
            ok, toasts = move_active_to_ready(page, project_id)
        else:
            ok, toasts = delete_project(page, project_id)
        if ok:
            log(tenant, f"    {project_id}: succeeded after material removal")
            return "done"
        log(tenant, f"    {project_id}: still blocked after material removal {toasts}")
    return "stuck"


def reauthenticate(page, tenant):
    """Recover from a dropped session mid-run."""
    log(tenant, "  re-authenticating")
    login(page)
    return select_tenant(page, tenant)


def clean_column(page, column, tenant, limit, dry_run, shard=None, max_passes=6):
    """Clear a column, re-scanning until it stops shrinking."""
    counts = {"done": 0, "stuck": 0, "skipped": 0}
    stuck_ids = set()
    consecutive_failures = 0

    for pass_no in range(1, max_passes + 1):
        try:
            ids = collect_ids(page, column)
        except Exception as exc:
            log(tenant, f"  {column}: could not read board ({exc})")
            break

        todo = [i for i in ids if i not in stuck_ids]
        if shard:
            # Split the work across sibling processes. Sharding on the id keeps
            # the split stable as the board shrinks, so no project is claimed twice.
            index, total = shard
            todo = [i for i in todo if int(i[-6:], 16) % total == index]
        if limit:
            todo = todo[:limit]
        log(tenant, f"  {column}: pass {pass_no} — {len(ids)} on board, {len(todo)} to process")
        if not todo:
            break

        progressed = False
        for project_id in todo:
            try:
                outcome = process_project(page, project_id, column, tenant, dry_run)
            except Exception as exc:
                log(tenant, f"    {project_id}: error {type(exc).__name__}: {exc}")
                outcome = "stuck"
            counts[outcome] += 1
            if outcome == "done":
                progressed = True
                consecutive_failures = 0
            elif outcome == "stuck":
                stuck_ids.add(project_id)
                consecutive_failures += 1
                # A run this long usually means the session dropped rather than
                # every project being genuinely undeletable — re-login and let
                # the next pass retry them.
                if consecutive_failures >= 8:
                    log(tenant, f"  {column}: {consecutive_failures} failures in a row")
                    try:
                        if reauthenticate(page, tenant):
                            stuck_ids.clear()
                            consecutive_failures = 0
                            progressed = True
                            break
                    except Exception as exc:
                        log(tenant, f"  re-auth failed: {exc}")

        if dry_run or limit or not progressed:
            break

    if stuck_ids:
        log(tenant, f"  {column}: {len(stuck_ids)} project(s) left in place")
    return counts, sorted(stuck_ids)


def clean_tenant(args):
    tenant, headless, limit, dry_run, columns, shard = args
    report = {"tenant": tenant, "columns": {}, "stuck": {},
              "started": datetime.now().isoformat()}
    if shard:
        report["shard"] = f"{shard[0]}/{shard[1]}"
    started = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        # Explicit 1920x1080 — no_viewport gives an 800x600 headless window that
        # clips the right-hand action buttons.
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        page.set_default_timeout(30000)
        try:
            login(page)
            if not select_tenant(page, tenant):
                log(tenant, "tenant not available for this account — skipping")
                report["error"] = "tenant-not-available"
                return report

            for column in columns:
                counts, stuck = clean_column(page, column, tenant, limit, dry_run, shard)
                report["columns"][column] = counts
                if stuck:
                    report["stuck"][column] = stuck
                log(tenant, f"  {column}: done={counts['done']} stuck={counts['stuck']}")
        except Exception as exc:
            log(tenant, f"FAILED: {type(exc).__name__}: {exc}")
            report["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            context.close()
            browser.close()

    report["seconds"] = round(time.time() - started, 1)
    total = sum(c["done"] for c in report["columns"].values())
    log(tenant, f"FINISHED — {total} project(s) removed in {report['seconds']}s")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    suffix = f"_{shard[0]}of{shard[1]}" if shard else ""
    (REPORT_DIR / f"cleanup_{tenant}{suffix}.json").write_text(json.dumps(report, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tenants", default=",".join(ALL_TENANTS),
                        help="comma-separated tenant list")
    parser.add_argument("--columns", default=",".join(COLUMNS_ORDER),
                        help="comma-separated column list")
    parser.add_argument("--workers", type=int, default=4,
                        help="tenants processed in parallel (default 4)")
    parser.add_argument("--limit", type=int, default=0,
                        help="process at most N projects per column (0 = all)")
    parser.add_argument("--dry-run", action="store_true",
                        help="open each project but delete nothing")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    parser.add_argument("--shard", default=None, metavar="I/N",
                        help="process only shard I of N (run siblings in parallel)")
    args = parser.parse_args()

    shard = None
    if args.shard:
        index, total = (int(part) for part in args.shard.split("/"))
        if not 0 <= index < total:
            parser.error(f"--shard index must be in 0..{total - 1}")
        shard = (index, total)

    tenants = [t.strip().upper() for t in args.tenants.split(",") if t.strip()]
    columns = [c.strip() for c in args.columns.split(",") if c.strip()]
    jobs = [(t, not args.headed, args.limit, args.dry_run, columns, shard) for t in tenants]

    print(f"Cleaning {len(tenants)} tenant(s): {', '.join(tenants)}")
    print(f"Columns: {' -> '.join(columns)}")
    print(f"Workers: {args.workers}  dry-run: {args.dry_run}  limit: {args.limit or 'none'}"
          + (f"  shard: {args.shard}" if shard else ""))
    print("=" * 70, flush=True)

    started = time.time()
    if args.workers > 1 and len(jobs) > 1:
        with Pool(processes=min(args.workers, len(jobs))) as pool:
            reports = pool.map(clean_tenant, jobs)
    else:
        reports = [clean_tenant(job) for job in jobs]

    print("=" * 70)
    print("CLEANUP COMPLETE")
    print("=" * 70)
    grand = 0
    for report in reports:
        total = sum(c["done"] for c in report["columns"].values())
        stuck = sum(len(v) for v in report["stuck"].values())
        grand += total
        detail = "  ".join(f"{col}:{c['done']}" for col, c in report["columns"].items())
        note = f"  ERROR={report['error']}" if report.get("error") else ""
        print(f"{report['tenant']:<5} removed={total:<5} stuck={stuck:<4} {detail}{note}")
    print(f"\nTotal removed: {grand}   elapsed: {round(time.time() - started)}s")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    summary = REPORT_DIR / "cleanup_summary.json"
    summary.write_text(json.dumps(reports, indent=2))
    print(f"Reports: {summary}")


if __name__ == "__main__":
    main()
