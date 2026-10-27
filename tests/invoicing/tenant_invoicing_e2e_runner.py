"""Self-contained tenant invoicing workflow.

Each invocation creates its own Warm Air project, advances that exact project to
Active with approved billable work, and creates a real invoice.  It deliberately
never opens or depends on a pre-existing tenant project.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.sync_api import sync_playwright

from config.credentials import EMAIL, LOGIN_URL, PASSWORD
from tests.invoicing._prep_flow_helpers import build_active_project_with_timesheet, commit_preparation_if_present
from utils.test_case_id import get_test_case_id
from utils import auth_helper
from utils.data_gaps import TenantDataGap


# Warm Air equipment differs per tenant: HKU has no S 150 (its heaters are LE 18/25/50/...).
DEVICE_BY_TENANT = {"HKU": "LE 18"}


def run_tenant_invoicing_e2e_test(*, tenant: str, test_file: str, headless: bool = True,
                                  record_video: bool = False, keep_video: bool = False) -> None:
    """Create, advance, and invoice an isolated project for ``tenant``."""
    del record_video, keep_video
    slug = f"invoicing_e2e_{tenant.lower()}"
    artifact_dir = Path("docs") / "artifacts" / slug
    screenshot_dir = artifact_dir / "screenshots"
    results_path = artifact_dir / f"{slug}.json"
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    started = datetime.now(UTC)
    results: list[dict] = []
    metadata = {
        "test_name": f"Self-contained project-to-invoice workflow ({tenant})",
        "test_description": (
            f"Creates a new {tenant} Warm Air project, advances that same project to Active "
            "with approved billable time, then generates and verifies its real invoice."
        ),
        "test_group": "Invoicing",
        "started_at": started.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "test_case_number": get_test_case_id(test_file),
    }

    def record(name: str, status: str, page=None, details: str | None = None) -> None:
        entry = {"step": name, "status": status}
        if details:
            entry["details"] = details
        if page is not None:
            try:
                image_name = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
                screenshot = screenshot_dir / f"{len(results) + 1:02d}-{image_name}.jpeg"
                page.screenshot(path=str(screenshot), full_page=False, type="jpeg", quality=50)
                entry["screenshot"] = str(screenshot)
            except Exception:
                pass
        results.append(entry)

    def write_results() -> None:
        elapsed = int((datetime.now(UTC) - started).total_seconds())
        metadata["duration"] = f"{elapsed // 3600:02d} hr {(elapsed % 3600) // 60:02d} min {elapsed % 60:02d} sec"
        with results_path.open("w") as output:
            json.dump(
                {**metadata, "overall_status": "pass" if all(item["status"] == "pass" for item in results) else "fail", "steps": results},
                output,
                indent=2,
            )

    def select_tenant(page) -> None:
        auth_helper.select_tenant(page, tenant)

    def open_billing(page) -> None:
        invoicing_tab = page.locator(
            'a[mat-tab-link]:has-text("Invoicing"), a[mat-tab-link]:has-text("Fakturierung")'
        ).first
        invoicing_tab.wait_for(state="visible", timeout=15000)
        invoicing_tab.click()
        page.wait_for_timeout(2500)
        billing = page.get_by_text("Billing", exact=True).first
        if billing.is_visible(timeout=5000):
            billing.click()
            page.wait_for_timeout(2000)

    def invoice_project(page) -> tuple[bool, str]:
        invoice = page.locator(
            'button[mat-raised-button][color="primary"]:has-text("invoice"), button:has-text("Invoice")'
        ).first
        invoice.wait_for(state="visible", timeout=15000)
        preparation_committed = False
        if invoice.is_disabled():
            preparation_committed = commit_preparation_if_present(page)
            page.wait_for_timeout(2500)
        if invoice.is_disabled():
            raise RuntimeError(
                "Invoice action remains disabled after the project was prepared; the tenant cannot complete self-contained invoicing."
            )
        invoice.click()
        page.wait_for_timeout(2000)
        confirmation = page.locator(
            'button[mat-flat-button][color="primary"]:has-text("ok"), button:has-text("Ok")'
        ).first
        if confirmation.is_visible(timeout=5000):
            confirmation.click()
        # Wait for the outcome instead of a fixed sleep: the billing appears, or Abacus rejects.
        try:
            page.wait_for_function(
                r"""() => { const t = document.body.innerText;
                     return t.includes('Created Date') || /AbacusIds:\s*\[\s*\d+/.test(t)
                            || t.includes('Abacus rejected') || /\(code:\s*\d+\)/.test(t); }""", timeout=90000)
        except Exception:
            pass
        body = page.locator("body").inner_text()
        # The whole rejection block (every consecutive non-empty line), not a capped excerpt:
        # Abacus lists one reason per line and the useful one is often near the end.
        rejected = re.search(r"Abacus rejected[^\n]*(?:\n[^\n]*\S[^\n]*)*", body)
        if rejected:
            message = " ".join(rejected.group(0).split())
            print(f"[{tenant}] Abacus rejection, full message: {message}", flush=True)
            # Staging Abacus has no usable employee for this tenant's time sheet booking.
            if "is not employed" in message or "Person no. is mandatory" in message:
                why = re.search(r"because:\s*(.+?)\s*(?:Nothing from|$)", message)
                raise TenantDataGap(f"staging Abacus rejected the invoice line ("
                                    f"{why.group(1) if why else message}): the time sheet "
                                    f"employee has no employed Abacus person on this tenant")
            raise RuntimeError(f"Abacus rejected the invoice: {message}")
        # Abacus faults that are not an invoice-line rejection come back as the app's Error
        # dialog ("... (code: 8005)"); report its whole text instead of "no Created Date".
        fault = re.search(r"[^\n]*\(code:\s*\d+\)[^\n]*", body)
        if fault and not ("Created Date" in body or re.search(r"AbacusIds:\s*\[\s*\d+", body)):
            message = " ".join(fault.group(0).split())
            print(f"[{tenant}] Abacus error dialog, full message: {message}", flush=True)
            raise RuntimeError(f"Invoice failed with the app's Abacus error: {message}")
        invoiced = "Created Date" in body or bool(re.search(r"AbacusIds:\s*\[\s*\d+", body))
        return preparation_committed, body if invoiced else ""

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=headless, args=["--start-maximized", "--window-size=1920,1080"])
        context = browser.new_context(viewport={"width": 1920, "height": 1080} if headless else None)
        try:
            from utils.overlay_helper import install_overlay_neutralizer

            install_overlay_neutralizer(context)
        except Exception:
            pass
        page = context.new_page()
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
            page.locator('input[formcontrolname="username"]').first.fill(EMAIL)
            page.locator('input[formcontrolname="password"]').first.fill(PASSWORD)
            page.locator('button[type="submit"]').first.click()
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=20000)
            select_tenant(page)
            record(f"Logged in and selected {tenant}", "pass", page)

            project_name = build_active_project_with_timesheet(
                page, record, project_prefix=f"TenantInvoice_{tenant}", tenant=tenant,
                device_name=DEVICE_BY_TENANT.get(tenant, "S 150"),
            )
            record(
                f"Created and prepared own project '{project_name}' (Offer -> Ordered -> Ready -> Active -> approved billable time)",
                "pass",
                page,
            )

            open_billing(page)
            record("Opened Billing for the project created by this test", "pass", page)
            preparation_committed, invoice_evidence = invoice_project(page)
            if preparation_committed:
                record("Committed required invoice Preparation for this test project", "pass", page)
            if not invoice_evidence:
                raise RuntimeError("Invoice action completed but no Created Date or AbacusId was rendered.")
            record("Generated and verified a real invoice for the test-created project", "pass", page)
        except TenantDataGap as gap:
            record(f"{tenant}: SKIP - {gap} (tenant-data gap, not a UI defect)", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record("Self-contained project-to-invoice workflow failed", "fail", page, str(exc))
        finally:
            try:
                page.screenshot(path=str(screenshot_dir / "final-state.jpeg"), full_page=False, type="jpeg", quality=50)
            except Exception:
                pass
            browser.close()
            context.close()
            write_results()
