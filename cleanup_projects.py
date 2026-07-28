#!/usr/bin/env python3
"""Interactive cleanup for kanban-board projects and potential projects.

Prompts for a tenant, then clears either the kanban board (Invoicing -> Active
-> Ready -> Ordered -> Offered) or the potential-projects list.

The kanban half delegates to ``cleanup_projects_all.py``, which is the same
engine the unattended all-tenant run uses. That matters because projects
holding material used to be skipped: the app blocks the transition with a
"Equipment still associated" warning (a snackbar, with no dialog at all). The
shared engine detects that, returns the material still on the object via the
Material List (Save -> Confirm -> Approve — a saved return is only a proposal
and does not release the material), strips the equipment plan in the edit
view's Devices tab, and retries.

To clean every tenant unattended instead, use the other script directly:

    python cleanup_projects_all.py                   # all tenants
    python cleanup_projects_all.py --tenants SET,HKU
"""

from playwright.sync_api import sync_playwright

from cleanup_projects_all import (
    ALL_TENANTS,
    COLUMNS_ORDER,
    clean_column,
    login,
    select_tenant,
)


def get_user_input():
    """Get tenant selection and cleanup type from user."""
    print("\n" + "=" * 60)
    print("PROJECT CLEANUP SCRIPT")
    print("=" * 60)

    print(f"\nAvailable tenants: {', '.join(ALL_TENANTS)}")
    print("(enter ALL to clean every tenant — kanban only)")
    tenant = input("Enter tenant name (exact match): ").strip()

    if not tenant:
        print("Error: Tenant name cannot be empty")
        return None, None

    print("\nCleanup options:")
    print("1. Kanban board projects (Invoicing -> Active -> Ready -> Ordered -> Offered)")
    print("2. Potential projects")
    cleanup_type = input("Enter option (1 or 2): ").strip()

    if cleanup_type not in ["1", "2"]:
        print("Error: Invalid option")
        return None, None

    if tenant.upper() == "ALL" and cleanup_type != "1":
        print("Error: ALL is only supported for kanban cleanup (option 1)")
        return None, None

    if cleanup_type == "1":
        print(f"\n⚠️  WARNING: This will delete ALL projects in ALL columns for '{tenant}'")
        print("Columns will be cleaned in order: Invoicing -> Active -> Ready -> Ordered -> Offered")
        print("Projects holding material will have it returned/stripped first.")
    else:
        print(f"\n⚠️  WARNING: This will delete ALL potential projects for tenant '{tenant}'")

    confirm = input("Type 'YES' to confirm: ").strip()

    if confirm != "YES":
        print("Operation cancelled")
        return None, None

    return tenant, cleanup_type


def cleanup_kanban(page, tenant):
    """Clear every kanban column for one tenant. Returns per-column counts."""
    totals = {}
    all_stuck = {}
    for column in COLUMNS_ORDER:
        print(f"\n{'=' * 60}")
        print(f"CLEANING COLUMN: {column}")
        print(f"{'=' * 60}")
        counts, stuck = clean_column(page, column, tenant, limit=0, dry_run=False)
        totals[column] = counts["done"]
        if stuck:
            all_stuck[column] = stuck
    return totals, all_stuck


def navigate_to_potential_projects(page):
    """Navigate to Potential Projects page."""
    print("[INFO] Navigating to Potential Projects")
    link = page.locator('a:has-text("Potential Project")').first
    link.wait_for(state="visible", timeout=10000)
    link.click()
    page.wait_for_timeout(3000)


def get_first_potential_project(page):
    """Get the first potential project from the table."""
    try:
        page.wait_for_timeout(1000)
        rows = page.locator('tbody[role="rowgroup"] tr[role="row"]').all()
        print(f"[DEBUG] Found {len(rows)} potential project(s)")
        return rows[0] if rows else None
    except Exception as exc:
        print(f"[ERROR] Could not get potential project: {exc}")
        return None


def delete_potential_project(page, project_row):
    """Delete a potential project by opening it, then X, then OK."""
    try:
        project_link = project_row.locator('td a').first
        project_text = project_link.inner_text()
        print(f"[INFO] Deleting potential project: {project_text}")

        project_link.click()
        page.wait_for_timeout(2000)

        clear_button = page.locator('mat-icon:has-text("clear")').first
        clear_button.wait_for(state="visible", timeout=5000)
        clear_button.click()
        page.wait_for_timeout(1500)

        ok_button = page.locator(
            'button[mat-flat-button][color="primary"]:has-text("ok")').first
        ok_button.wait_for(state="visible", timeout=5000)
        ok_button.click()
        page.wait_for_timeout(2000)

        print(f"[SUCCESS] Deleted potential project: {project_text}")
        return True
    except Exception as exc:
        print(f"[ERROR] Failed to delete potential project: {exc}")
        return False


def cleanup_potential_projects(page):
    """Delete all potential projects."""
    print("\n[INFO] Starting cleanup of Potential Projects")

    deleted_count = 0
    for _ in range(1000):  # safety limit
        project_row = get_first_potential_project(page)
        if project_row is None:
            print("\n[COMPLETE] No more potential projects found")
            break

        if delete_potential_project(page, project_row):
            deleted_count += 1
            print(f"[PROGRESS] Deleted {deleted_count} potential project(s)")
            page.wait_for_timeout(2000)
        else:
            print("[WARNING] Failed to delete potential project, stopping")
            break

    print(f"\n[SUMMARY] Total potential projects deleted: {deleted_count}")
    return deleted_count


def main():
    tenant, cleanup_type = get_user_input()
    if not tenant or not cleanup_type:
        return

    tenants = ALL_TENANTS if tenant.upper() == "ALL" else [tenant]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        # Explicit 1920x1080 — no_viewport gives an 800x600 window that clips
        # the right-hand action buttons.
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        page.set_default_timeout(30000)

        try:
            login(page)

            if cleanup_type == "1":
                grand_total = 0
                for name in tenants:
                    print(f"\n{'#' * 60}")
                    print(f"TENANT: {name}")
                    print(f"{'#' * 60}")
                    if not select_tenant(page, name):
                        print(f"[WARNING] Tenant '{name}' not available — skipping")
                        continue

                    totals, stuck = cleanup_kanban(page, name)

                    print("\n" + "=" * 60)
                    print(f"CLEANUP COMPLETE — {name}")
                    print("=" * 60)
                    for column in COLUMNS_ORDER:
                        print(f"  {column}: {totals.get(column, 0)}")
                    print(f"  Total: {sum(totals.values())}")
                    if stuck:
                        print("  Left in place (could not be removed):")
                        for column, ids in stuck.items():
                            print(f"    {column}: {len(ids)} — {', '.join(ids)}")
                    grand_total += sum(totals.values())

                if len(tenants) > 1:
                    print(f"\nGrand total across {len(tenants)} tenant(s): {grand_total}")
            else:
                if not select_tenant(page, tenant):
                    print(f"[ERROR] Tenant '{tenant}' not available")
                    return
                navigate_to_potential_projects(page)
                deleted = cleanup_potential_projects(page)

                print("\n" + "=" * 60)
                print("CLEANUP COMPLETE")
                print("=" * 60)
                print(f"Tenant: {tenant}")
                print(f"Total potential projects deleted: {deleted}")

            print("=" * 60 + "\n")

        except Exception as exc:
            print(f"\n[ERROR] Script failed: {exc}")
            import traceback
            traceback.print_exc()

        finally:
            print("\n[INFO] Closing browser in 3 seconds...")
            page.wait_for_timeout(3000)
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
