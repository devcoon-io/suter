"""
Test case: Contacts Verification Test
Verifies that the contact information (Email, Phone, Platform) is present in the dashboard
after switching to each tenant (SET, SUR, SUD, HAG, HKU, E4R, DIV).
"""

import argparse
import json
import os
import re
import sys
sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from utils.test_case_id import get_test_case_id

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from config.credentials import LOGIN_URL, EMAIL, PASSWORD
from utils.helpers import convert_video_to_mp4

# Test configuration
test_name = "Contacts Verification Test"
test_description = "Verifies that contact information (Email, Phone, Platform) is present for all tenants."
test_group = "Dashboard Functionality"
test_slug = "contacts"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# Tenants to test
TENANTS = ["SET", "SUR", "SUD", "HAG", "HKU", "E4R", "DIV"]

# Expected contact information
EXPECTED_CONTACTS = {
    "email": "support@sutergruppe.ch",
    "phone": "+41 44 743 51 50",
    "platform": "sutergruppe.atlassian.net"
}


def slugify(value: str) -> str:
    """Create a filesystem-friendly slug from the step name."""
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page:
        screenshot_name = f"{len(results) + 1:02d}-{slugify(name)}.jpeg"
        screenshot_path = SCREENSHOT_DIR / screenshot_name
        page.screenshot(path=str(screenshot_path), full_page=False, type="jpeg", quality=50)
        entry["screenshot"] = str(screenshot_path)
    results.append(entry)


def run_contacts_test(headless=True, record_video=False, keep_video=False):
    # Remove existing artifact directory if it exists
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    # Track test start time
    test_start_time = datetime.now(UTC)
    test_metadata = {
        "test_name": test_name,
        "test_description": test_description,
        "test_group": test_group,
        "started_at": test_start_time.strftime("%Y-%m-%d %H:%M:%S UTC"),
    "test_case_number": get_test_case_id(__file__)
    }
    video_filename = None
    
    # Track tenant results separately
    tenant_results = {}

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--start-maximized"])
        
        # Configure video recording if enabled and not in headless mode
        context_options = {"viewport": {"width": 1920, "height": 1080}}
        if record_video and not headless:
            video_dir = ARTIFACT_DIR / "videos"
            video_dir.mkdir(parents=True, exist_ok=True)
            context_options["record_video_dir"] = str(video_dir)
            context_options["record_video_size"] = {"width": 1280, "height": 720}
        
        context = browser.new_context(**context_options)
        from utils.overlay_helper import install_overlay_neutralizer
        install_overlay_neutralizer(context)
        page = context.new_page()

        zoom_level = os.environ.get('PLAYWRIGHT_ZOOM')
        if zoom_level:
            def apply_zoom():
                try:
                    page.evaluate(f"document.body.style.zoom = '{zoom_level}'")
                except Exception:
                    pass
            page.on("load", lambda: apply_zoom())

        # Step 1: Navigate to login page
        try:
            page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=10000)
            record_step(results, "Login page loaded", "pass", page)
        except PlaywrightTimeoutError as exc:
            record_step(results, "Login page loaded", "fail", page, f"Timeout loading login page: {exc}")
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata, tenant_results)
            browser.close()
            return

        # Step 2: Fill credentials
        try:
            email_input = page.locator('input[formcontrolname="username"]').first
            email_input.wait_for(state="visible", timeout=5000)
            email_input.fill(EMAIL)
            
            password_input = page.locator('input[formcontrolname="password"]').first
            password_input.fill(PASSWORD)
            record_step(results, "Filled credentials", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Filled credentials", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata, tenant_results)
            browser.close()
            return

        # Step 3: Submit login form
        try:
            login_button = page.locator('button[type="submit"]:has-text("login")').first
            login_button.click()
            page.wait_for_timeout(1000)
            record_step(results, "Submitted login form", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Submitted login form", "fail", page, str(exc))
            test_metadata["duration"] = "00 hr 00 min 00 sec"
            write_results(results, test_metadata, tenant_results)
            browser.close()
            return

        # Step 4: Verify login successful
        try:
            page.wait_for_url(lambda url: "login" not in url.lower(), timeout=10000)
            record_step(results, "Login successful", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Login successful", "fail", page, f"URL after submit: {page.url}, error: {exc}")
            write_results(results, test_metadata, tenant_results)
            browser.close()
            return

        # Step 5: Wait for page to fully load
        page.wait_for_timeout(2000)
        record_step(results, "Page fully loaded after login", "pass", page)

        # Step 6: For each tenant, switch and verify contacts are present
        dropdown_xpath = "/html/body/app-root/div/div[1]/app-side-nav-bar/div/div/div[1]/div[1]/div[2]/div[1]/mat-form-field/div"
        
        for tenant in TENANTS:
            try:
                # Click dropdown
                page.locator(f"xpath={dropdown_xpath}").click()
                page.wait_for_timeout(1000)
                
                # Select tenant option
                tenant_option = page.locator(f'mat-option:has-text("{tenant}")').first
                tenant_option.wait_for(state="visible", timeout=5000)
                tenant_option.click()
                page.wait_for_timeout(2000)
                
                record_step(results, f"Switched to tenant {tenant}", "pass", page)
                
            except Exception as exc:  # noqa: BLE001
                record_step(results, f"Switched to tenant {tenant}", "fail", page, str(exc))
                tenant_results[tenant] = "fail"
                continue
            
            # Verify contacts are present
            try:
                # Look for the helpdesk div containing contact information
                helpdesk_selectors = [
                    'div.helpdesk',
                    'a.nav-link-icon:has(div.helpdesk)',
                ]
                
                contacts_found = False
                found_contacts = {}
                missing_contacts = []
                
                for selector in helpdesk_selectors:
                    try:
                        helpdesk = page.locator(selector).first
                        helpdesk.wait_for(state="visible", timeout=3000)
                        helpdesk_text = helpdesk.inner_text()
                        contacts_found = True
                        
                        # Check for email
                        if EXPECTED_CONTACTS["email"] in helpdesk_text:
                            found_contacts["email"] = EXPECTED_CONTACTS["email"]
                        else:
                            missing_contacts.append(f"Email: {EXPECTED_CONTACTS['email']}")
                        
                        # Check for phone
                        if EXPECTED_CONTACTS["phone"] in helpdesk_text:
                            found_contacts["phone"] = EXPECTED_CONTACTS["phone"]
                        else:
                            missing_contacts.append(f"Phone: {EXPECTED_CONTACTS['phone']}")
                        
                        # Check for platform
                        if EXPECTED_CONTACTS["platform"] in helpdesk_text:
                            found_contacts["platform"] = EXPECTED_CONTACTS["platform"]
                        else:
                            missing_contacts.append(f"Platform: {EXPECTED_CONTACTS['platform']}")
                        
                        break
                    except Exception:
                        continue
                
                if not contacts_found:
                    record_step(results, f"Contacts present for {tenant}", "fail", page, 
                               "Helpdesk/contacts section not found")
                    tenant_results[tenant] = "fail"
                    continue
                
                # Verify all contacts are present
                if missing_contacts:
                    record_step(results, f"Contacts present for {tenant}", "fail", page,
                               f"Missing contacts: {', '.join(missing_contacts)}. Found: {found_contacts}")
                    tenant_results[tenant] = "fail"
                else:
                    record_step(results, f"Contacts present for {tenant}", "pass", page,
                               f"All contacts found: Email={found_contacts.get('email')}, Phone={found_contacts.get('phone')}, Platform={found_contacts.get('platform')}")
                    tenant_results[tenant] = "pass"
                    
            except Exception as exc:  # noqa: BLE001
                record_step(results, f"Contacts present for {tenant}", "fail", page, str(exc))
                tenant_results[tenant] = "fail"
                continue

        try:
            # Take final screenshot
            page.screenshot(path=str(SCREENSHOT_DIR / "final-contacts-test-complete.jpeg"), full_page=False, type="jpeg", quality=50)
            record_step(results, "Final screenshot captured - Contacts test complete", "pass", page)
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Final screenshot captured", "fail", page, str(exc))
        finally:
            # Save video if recording
            if record_video and not headless:
                page.close()
                video_path = page.video.path()
                video_filename = Path(video_path).name
                video_path = convert_video_to_mp4(video_path)
                video_filename = Path(video_path).name
                print(f"Video saved to: {video_path}")
            
            browser.close()
            
            # Calculate test duration
            test_end_time = datetime.now(UTC)
            duration_seconds = (test_end_time - test_start_time).total_seconds()
            hours = int(duration_seconds // 3600)
            minutes = int((duration_seconds % 3600) // 60)
            seconds = int(duration_seconds % 60)
            
            test_metadata["duration"] = f"{hours:02d} hr {minutes:02d} min {seconds:02d} sec"
            if video_filename:
                test_metadata["video_file"] = video_filename
            
            write_results(results, test_metadata, tenant_results)

            # Delete video if test passed and keep_video is False
            if video_filename and not keep_video:
                all_passed = all(step.get("status") == "pass" for step in results)
                if all_passed:
                    video_path = ARTIFACT_DIR / "videos" / video_filename
                    if video_path.exists():
                        os.remove(video_path)
                        print(f"Test passed - video deleted: {video_filename}")
                        # Remove video_file from metadata if it was added
                        if "video_file" in test_metadata:
                            del test_metadata["video_file"]
                        # Rewrite results without video_file
                        write_results(results, test_metadata, tenant_results)
            
            context.close()


def write_results(results, test_metadata=None, tenant_results=None):
    # Determine overall status
    all_passed = all(step.get("status") == "pass" for step in results)
    output = {
        "overall_status": "pass" if all_passed else "fail",
        "steps": results
    }
    
    # Add test metadata if provided
    if test_metadata:
        output = {**test_metadata, **output}
    
    # Add tenant-specific results
    if tenant_results:
        output["tenant_results"] = tenant_results
    
    with open(RESULTS_PATH, "w") as f:
        json.dump(output, f, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Playwright contacts verification test with optional headless mode")
    parser.add_argument(
        "--headless",
        action="store_true",
        default=False,
        help="Run browser in headless mode (default: visible browser)"
    )
    parser.add_argument(
        "--record-video",
        action="store_true",
        default=False,
        help="Record video (only works in non-headless mode)"
    )
    parser.add_argument(
        "--keep-video",
        action="store_true",
        default=False,
        help="Keep video files even when test passes (only applies when --record-video is used)"
    )
    args = parser.parse_args()
    run_contacts_test(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
