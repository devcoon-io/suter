#!/usr/bin/env python3
"""
Cleanup script for deleting projects from kanban board columns.
This script allows you to select a tenant, then deletes all projects in all columns
starting from Invoicing (5) down to Offered (1).
"""

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from pathlib import Path
import time


# Columns in order from 5 to 1 (Invoicing -> Offered)
COLUMNS_ORDER = ["Invoicing", "Active", "Ready", "Ordered", "Offered"]


def get_user_input():
    """Get tenant selection and cleanup type from user."""
    print("\n" + "="*60)
    print("PROJECT CLEANUP SCRIPT")
    print("="*60)
    
    print("\nAvailable tenants: SET, SUD, SUR, HAG, E4R, HKU, DIV, etc.")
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
    
    if cleanup_type == "1":
        print(f"\n⚠️  WARNING: This will delete ALL projects in ALL columns for tenant '{tenant}'")
        print("Columns will be cleaned in order: Invoicing -> Active -> Ready -> Ordered -> Offered")
    else:
        print(f"\n⚠️  WARNING: This will delete ALL potential projects for tenant '{tenant}'")
    
    confirm = input("Type 'YES' to confirm: ").strip()
    
    if confirm != "YES":
        print("Operation cancelled")
        return None, None
    
    return tenant, cleanup_type


def fill_first_available(page, selectors, value):
    """Fill the first available input from a list of selectors."""
    for selector in selectors:
        try:
            element = page.locator(selector).first
            if element.count() > 0:
                element.fill(value)
                return
        except Exception:
            continue
    raise Exception(f"None of the selectors matched: {selectors}")


def click_first_available(page, selectors):
    """Click the first available element from a list of selectors."""
    for selector in selectors:
        try:
            element = page.locator(selector).first
            if element.count() > 0:
                element.click()
                return
        except Exception:
            continue
    raise Exception(f"None of the selectors matched: {selectors}")


def login_and_navigate(page, tenant):
    """Login and navigate to Projects page for specified tenant."""
    print(f"\n[INFO] Logging in to {LOGIN_URL}")
    page.goto(LOGIN_URL, wait_until="networkidle", timeout=15000)
    page.wait_for_timeout(2000)
    
    # Fill credentials
    print("[INFO] Filling credentials")
    fill_first_available(
        page,
        [
            'input[type="email"]',
            'input[name="email"]',
            'input[name="username"]',
            'input[placeholder*="Email" i]',
            'input[placeholder*="E-mail" i]',
        ],
        EMAIL
    )
    fill_first_available(
        page,
        [
            'input[type="password"]',
            'input[name="password"]',
            'input[placeholder*="Password" i]',
        ],
        PASSWORD
    )
    
    # Submit login
    print("[INFO] Submitting login form")
    click_first_available(
        page,
        [
            'button[type="submit"]',
            'button:has-text("Sign in")',
            'button:has-text("Log in")',
            'button:has-text("Login")',
        ]
    )
    page.wait_for_timeout(3000)
    
    # Select tenant from dropdown
    print(f"[INFO] Selecting tenant: {tenant}")
    dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
    page.locator(f"xpath={dropdown_xpath}").click()
    page.wait_for_timeout(1000)
    
    tenant_option = page.locator(f'mat-option:has-text("{tenant}")').first
    tenant_option.wait_for(state="visible", timeout=5000)
    tenant_option.click()
    page.wait_for_timeout(2000)
    
    # Click Projects menu
    print("[INFO] Navigating to Projects")
    projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first
    projects_menu.click()
    page.wait_for_timeout(3000)  # Wait longer for kanban board to load


def click_all_button_for_column(page, column_name):
    """Click the 'All' button for the specified column if it exists."""
    try:
        # Find the column by its title
        column_title = page.locator(f'.kanbanBoard-block-wrap-title:has-text("{column_name}")').first
        
        # Find the parent kanbanBoard-block-wrap
        column_wrap = column_title.locator('xpath=ancestor::div[contains(@class, "kanbanBoard-block-wrap")]').first
        
        # Look for the "All" button within this column
        all_button = column_wrap.locator('button:has-text("All")').first
        
        if all_button.count() > 0:
            print(f"[INFO] Clicking 'All' button for {column_name} column")
            all_button.click()
            page.wait_for_timeout(2000)
            return True
        else:
            print(f"[INFO] No 'All' button found for {column_name} column")
            return False
    except Exception as e:
        print(f"[WARNING] Could not click 'All' button: {e}")
        return False


def get_last_project_in_column(page, column_name, offset=0):
    """Get the project card at position -(1+offset) from the end of the specified column.
    Returns (card, total_count). card is None when column is empty or offset exceeds count."""
    try:
        # Wait for kanban board to be visible
        page.wait_for_timeout(1000)

        # Find the column by its title
        column_title = page.locator(f'.kanbanBoard-block-wrap-title:has-text("{column_name}")').first

        if column_title.count() == 0:
            print(f"[DEBUG] Column title '{column_name}' not found")
            return None, 0

        # Find the parent kanbanBoard-block-wrap
        column_wrap = column_title.locator('xpath=ancestor::div[contains(@class, "kanbanBoard-block-wrap")]').first

        # Get all project cards in this column (excluding buttons)
        project_cards = column_wrap.locator('.kanbanBoard-block-wrap-content.ng-star-inserted').all()
        total_count = len(project_cards)

        print(f"[DEBUG] Found {total_count} project card(s) in '{column_name}' column (offset={offset})")

        if total_count == 0 or offset >= total_count:
            return None, total_count

        # Return the card at -(1+offset) from the end
        return project_cards[-(1 + offset)], total_count
    except Exception as e:
        print(f"[ERROR] Could not get project card: {e}")
        import traceback
        traceback.print_exc()
        return None, 0


def delete_project_active(page, project_card):
    """Move project from Active to Ready by clicking back arrow."""
    try:
        # Click on the project card
        project_link = project_card.locator('a').first
        project_text = project_link.inner_text()
        print(f"[INFO] Moving project to Ready: {project_text}")
        
        project_link.click()
        page.wait_for_timeout(2000)
        
        # Click the "Ready" button (back arrow)
        print("[INFO] Clicking 'Ready' button (back arrow)")
        ready_button = page.locator('button[mat-raised-button][color="primary"]:has(mat-icon:has-text("arrow_left")):has-text("Ready")').first
        ready_button.wait_for(state="visible", timeout=5000)
        ready_button.click()
        page.wait_for_timeout(1500)
        
        # Click OK button on confirmation dialog
        print("[INFO] Clicking OK button on confirmation dialog")
        ok_button = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
        ok_button.wait_for(state="visible", timeout=5000)
        ok_button.click()
        page.wait_for_timeout(2000)
        
        print(f"[SUCCESS] Moved project to Ready: {project_text}")
        return True
        
    except Exception as e:
        print(f"[ERROR] Failed to move project: {e}")
        return False


def delete_project_invoicing(page, project_card):
    """Delete project from Invoicing by clicking X and checking both checkboxes."""
    try:
        # Click on the project card
        project_link = project_card.locator('a').first
        project_text = project_link.inner_text()
        print(f"[INFO] Deleting project from Invoicing: {project_text}")
        
        project_link.click()
        page.wait_for_timeout(2000)
        
        # Click the X (clear) button to open deletion dialog
        print("[INFO] Clicking X button to open deletion dialog")
        clear_button = page.locator('button[mat-mini-fab][color="warn"]:has(mat-icon:has-text("clear"))').first
        clear_button.wait_for(state="visible", timeout=5000)
        clear_button.click()
        page.wait_for_timeout(1500)
        
        # Click both checkboxes
        print("[INFO] Checking both checkboxes")
        checkboxes = page.locator('mat-pseudo-checkbox').all()
        if len(checkboxes) >= 2:
            checkboxes[0].click()
            page.wait_for_timeout(500)
            checkboxes[1].click()
            page.wait_for_timeout(1500)
        
        # Click Archived button (using mat-flat-button)
        print("[INFO] Clicking Archived button")
        archived_button = page.locator('button[mat-flat-button][color="primary"]:has-text("Archived")').first
        archived_button.wait_for(state="visible", timeout=5000)
        archived_button.click(force=True)
        page.wait_for_timeout(2000)
        
        print(f"[SUCCESS] Deleted project from Invoicing: {project_text}")
        return True
        
    except Exception as e:
        print(f"[ERROR] Failed to delete project from Invoicing: {e}")
        return False


def delete_project_ready(page, project_card):
    """Delete project from Ready column (X button + OK confirmation only)."""
    try:
        # Click on the project card
        project_link = project_card.locator('a').first
        project_text = project_link.inner_text()
        print(f"[INFO] Deleting project from Ready: {project_text}")
        
        project_link.click()
        page.wait_for_timeout(2000)
        
        # Click the X (clear) button to open deletion dialog
        print("[INFO] Clicking X button to open deletion dialog")
        clear_button = page.locator('button[mat-mini-fab][color="warn"]:has(mat-icon:has-text("clear"))').first
        clear_button.wait_for(state="visible", timeout=5000)
        clear_button.click()
        page.wait_for_timeout(1500)
        
        # Click OK button on confirmation dialog
        print("[INFO] Clicking OK button to confirm deletion")
        ok_button = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
        ok_button.wait_for(state="visible", timeout=5000)
        ok_button.click()
        page.wait_for_timeout(2000)
        
        print(f"[SUCCESS] Deleted project from Ready: {project_text}")
        return True
        
    except Exception as e:
        print(f"[ERROR] Failed to delete project from Ready: {e}")
        return False


def delete_project_standard(page, project_card):
    """Delete project using standard flow (X button + dropdowns + OK) for Offered/Ordered."""
    try:
        # Click on the project card
        project_link = project_card.locator('a').first
        project_text = project_link.inner_text()
        print(f"[INFO] Deleting project: {project_text}")
        
        project_link.click()
        page.wait_for_timeout(2000)
        
        # Click the X (clear) button to open deletion dialog
        print("[INFO] Clicking X button to open deletion dialog")
        clear_button = page.locator('mat-icon:has-text("clear")').first
        clear_button.wait_for(state="visible", timeout=5000)
        clear_button.click()
        page.wait_for_timeout(1500)
        
        # Check if dropdowns exist (Offered column has them, Ordered doesn't)
        reason_dropdown = page.locator('mat-select[formcontrolname="reason"]').first
        
        if reason_dropdown.count() > 0:
            # Select Reason dropdown
            print("[INFO] Selecting Reason dropdown")
            reason_dropdown.wait_for(state="visible", timeout=3000)
            reason_dropdown.click()
            page.wait_for_timeout(1000)
            
            # Select first option (Too expensive)
            first_option = page.locator('mat-option').first
            first_option.wait_for(state="visible", timeout=3000)
            first_option.click()
            page.wait_for_timeout(1000)
            
            # Select Won by dropdown
            print("[INFO] Selecting Won by dropdown")
            wonby_dropdown = page.locator('mat-select[formcontrolname="wonBy"]').first
            wonby_dropdown.wait_for(state="visible", timeout=3000)
            wonby_dropdown.click()
            page.wait_for_timeout(1000)
            
            # Select first option (Krüger)
            first_option = page.locator('mat-option').first
            first_option.wait_for(state="visible", timeout=3000)
            first_option.click()
            page.wait_for_timeout(1000)
        
        # Click OK button to confirm deletion
        print("[INFO] Clicking OK button to confirm deletion")
        ok_button = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
        ok_button.wait_for(state="visible", timeout=5000)
        ok_button.click()
        page.wait_for_timeout(2000)
        
        print(f"[SUCCESS] Deleted project: {project_text}")
        return True
        
    except Exception as e:
        print(f"[ERROR] Failed to delete project: {e}")
        return False


def cleanup_column(page, column_name):
    """Delete all projects in the specified column.

    When a project cannot be deleted (e.g. devices still associated), its index is
    recorded and the script moves to the next-to-last project, continuing until every
    remaining project has been attempted.  Projects that consistently fail are left in
    place and reported at the end.
    """
    print(f"\n[INFO] Starting cleanup of '{column_name}' column")

    # Determine which delete function to use based on column
    if column_name == "Active":
        delete_func = delete_project_active
        action_name = "moved"
    elif column_name == "Invoicing":
        delete_func = delete_project_invoicing
        action_name = "deleted"
    elif column_name == "Ready":
        delete_func = delete_project_ready
        action_name = "deleted"
    else:
        delete_func = delete_project_standard
        action_name = "deleted"

    # Click "All" button if available
    click_all_button_for_column(page, column_name)

    deleted_count = 0
    failed_offset = 0   # how many projects from the end we are currently skipping
    max_iterations = 1000  # Safety limit

    for i in range(max_iterations):
        # Get the project at -(1+failed_offset) from the end
        project_card, total_count = get_last_project_in_column(page, column_name, failed_offset)

        if project_card is None:
            if total_count == 0:
                print(f"\n[COMPLETE] No more projects found in '{column_name}' column")
            else:
                print(f"\n[COMPLETE] {failed_offset} project(s) in '{column_name}' could not be deleted "
                      f"(devices/materials still associated) and were left in place")
            break

        # Attempt to delete/move the project
        if delete_func(page, project_card):
            deleted_count += 1
            print(f"[PROGRESS] {action_name.capitalize()} {deleted_count} project(s)")

            # Navigate back to Projects page
            projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first
            projects_menu.click()
            page.wait_for_timeout(2000)

            # Click "All" button again if available
            click_all_button_for_column(page, column_name)
            # Do NOT reset failed_offset — the stuck projects are still at the tail;
            # after this deletion the list is shorter so offset stays correct.
        else:
            failed_offset += 1
            print(f"[WARNING] Could not delete project (devices/materials associated). "
                  f"Moving {failed_offset} position(s) back from end and continuing...")

            # Navigate back so the next iteration starts from the kanban board
            try:
                projects_menu = page.locator('li:has(mat-icon[data-mat-icon-name="kanban"]) span:has-text("Projects")').first
                projects_menu.click()
                page.wait_for_timeout(2000)
                click_all_button_for_column(page, column_name)
            except Exception:
                pass

    print(f"\n[SUMMARY] Total projects {action_name}: {deleted_count}  |  Skipped (stuck): {failed_offset}")
    return deleted_count


def navigate_to_potential_projects(page):
    """Navigate to Potential Projects page."""
    print("[INFO] Navigating to Potential Projects")
    potential_projects_link = page.locator('a:has-text("Potential Project")').first
    potential_projects_link.wait_for(state="visible", timeout=10000)
    potential_projects_link.click()
    page.wait_for_timeout(3000)


def get_first_potential_project(page):
    """Get the first potential project from the table."""
    try:
        page.wait_for_timeout(1000)
        
        # Find all project rows in the table
        project_rows = page.locator('tbody[role="rowgroup"] tr[role="row"]').all()
        
        print(f"[DEBUG] Found {len(project_rows)} potential project(s)")
        
        if len(project_rows) == 0:
            return None
        
        # Return the first project row
        return project_rows[0]
    except Exception as e:
        print(f"[ERROR] Could not get potential project: {e}")
        import traceback
        traceback.print_exc()
        return None


def delete_potential_project(page, project_row):
    """Delete a potential project by clicking on it, then X button, then OK."""
    try:
        # Get project name from the row
        project_link = project_row.locator('td a').first
        project_text = project_link.inner_text()
        print(f"[INFO] Deleting potential project: {project_text}")
        
        # Click on the project link
        project_link.click()
        page.wait_for_timeout(2000)
        
        # Click the X (clear) button
        print("[INFO] Clicking X button to delete")
        clear_button = page.locator('mat-icon:has-text("clear")').first
        clear_button.wait_for(state="visible", timeout=5000)
        clear_button.click()
        page.wait_for_timeout(1500)
        
        # Click OK button on confirmation dialog
        print("[INFO] Clicking OK button to confirm deletion")
        ok_button = page.locator('button[mat-flat-button][color="primary"]:has-text("ok")').first
        ok_button.wait_for(state="visible", timeout=5000)
        ok_button.click()
        page.wait_for_timeout(2000)
        
        print(f"[SUCCESS] Deleted potential project: {project_text}")
        return True
        
    except Exception as e:
        print(f"[ERROR] Failed to delete potential project: {e}")
        return False


def cleanup_potential_projects(page):
    """Delete all potential projects."""
    print(f"\n[INFO] Starting cleanup of Potential Projects")
    
    deleted_count = 0
    max_iterations = 1000  # Safety limit
    
    for i in range(max_iterations):
        # Get the first potential project
        project_row = get_first_potential_project(page)
        
        if project_row is None:
            print(f"\n[COMPLETE] No more potential projects found")
            break
        
        # Delete the project
        if delete_potential_project(page, project_row):
            deleted_count += 1
            print(f"[PROGRESS] Deleted {deleted_count} potential project(s)")
            
            # Page should automatically reload to potential projects list
            page.wait_for_timeout(2000)
        else:
            print("[WARNING] Failed to delete potential project, skipping...")
            break
    
    print(f"\n[SUMMARY] Total potential projects deleted: {deleted_count}")
    return deleted_count


def main():
    """Main execution function."""
    # Get user input
    tenant, cleanup_type = get_user_input()
    
    if not tenant or not cleanup_type:
        return
    
    if cleanup_type == "1":
        print(f"\n[START] Cleaning up ALL kanban columns for tenant '{tenant}'")
    else:
        print(f"\n[START] Cleaning up ALL potential projects for tenant '{tenant}'")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(no_viewport=True)
        page = context.new_page()
        
        try:
            # Login and navigate
            login_and_navigate(page, tenant)
            
            if cleanup_type == "1":
                # Kanban board cleanup
                total_deleted = {}
                
                # Clean all columns in order: Invoicing -> Active -> Ready -> Ordered -> Offered
                for column_name in COLUMNS_ORDER:
                    print(f"\n{'='*60}")
                    print(f"CLEANING COLUMN: {column_name}")
                    print(f"{'='*60}")
                    
                    deleted_count = cleanup_column(page, column_name)
                    total_deleted[column_name] = deleted_count
                
                # Print summary
                print("\n" + "="*60)
                print("CLEANUP COMPLETE")
                print("="*60)
                print(f"Tenant: {tenant}")
                print("\nProjects deleted per column:")
                for column_name in COLUMNS_ORDER:
                    print(f"  {column_name}: {total_deleted[column_name]}")
                print(f"\nTotal projects deleted: {sum(total_deleted.values())}")
                print("="*60 + "\n")
            else:
                # Potential projects cleanup
                navigate_to_potential_projects(page)
                deleted_count = cleanup_potential_projects(page)
                
                # Print summary
                print("\n" + "="*60)
                print("CLEANUP COMPLETE")
                print("="*60)
                print(f"Tenant: {tenant}")
                print(f"Total potential projects deleted: {deleted_count}")
                print("="*60 + "\n")
            
        except Exception as e:
            print(f"\n[ERROR] Script failed: {e}")
            import traceback
            traceback.print_exc()
        
        finally:
            print("\n[INFO] Closing browser in 3 seconds...")
            page.wait_for_timeout(3000)
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
