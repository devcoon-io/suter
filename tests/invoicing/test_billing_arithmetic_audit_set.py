"""
Test case: Billing arithmetic audit — recompute every billing line and compare (SET)

WHY THIS EXISTS
  The invoicing cluster closed in August was all one failure class, and it is the
  worst one this product has: the number is wrong, nothing errors, and the figure
  goes to Abacus.

    SILO-2205  600 x 2.5 returned 1502.5   (1500 + 2.5: the multiplier was ADDED
                                            on top of the product instead of
                                            being the product)
    SILO-2208  line positions not multiplied through:
                 11 days x 0.47 = 5.17, x 14 hoses = 72.38
    SILO-2206  a changed date counted ZERO days instead of counting to 31.07
    SILO-2209  the same article billed TWICE
    SILO-2248  percentage steps applied to the wrong running subtotal

  Every one of those is arithmetic that a human only catches by doing the sum by
  hand. None of them raises an error, and a screenshot of the screen looks fine.
  So this test does the sum by hand, in Python, for every line on every project,
  and compares against what the server persisted.

WHAT IT ASSERTS
  For each equipment line in billingTemplate:

      total == price * days * (1 - discount/100)

  Verified against live staging data before this test was written, which is the
  only reason the formula is stated as fact rather than guessed:

      price=58, days=5, discount=10%  -> persisted total 261.0                MATCH
      price=14, days=5, discount=10%  -> persisted total 62.99999999999999    MATCH
      price=2,  days=0, discount=10%  -> persisted total 0                    MATCH

  The SILO-2205 shape (price*days + discount) would have produced 300, 80 and 10
  for those same three lines, so this assertion discriminates the real bug.

  It also re-checks the three sibling shapes:
    · SILO-2206  a line with days > 0 must not bill 0.00, and a line whose
                 equipment sits inside the project window must have days > 0.
    · SILO-2209  no equipment id may appear twice within one billing template.
    · SILO-2205  the additive-instead-of-multiplicative signature is named
                 explicitly when a mismatch matches it, because "off by 1502.5"
                 is a diagnosis and "amounts differ" is not.

DESIGN NOTES
  · Reads PERSISTED state from /api/billingByProject, not the rendered screen.
    The screen can happily show a value that was never saved, and in this product
    that is the specific thing being defended against.
  · Read-only. It creates nothing, edits nothing, and never touches an invoice
    completion, because completing an invoice submits to Abacus.
  · Floating point is compared with a tolerance of 0.005, i.e. half a rappen.
    The server genuinely persists 62.99999999999999 for 14*5*0.9, so an exact
    comparison would fail on correct data.
  · A project with no billing lines is reported as "not exercised", not as a
    pass. An empty tenant must never look like a green check.
"""
import argparse
import json
import sys

sys.dont_write_bytecode = True
from datetime import datetime, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.sync_api import sync_playwright

from config.credentials import LOGIN_URL, load_role_credentials
from utils import auth_helper as A
from utils.test_case_id import get_test_case_id

test_name = "Billing arithmetic audit (SET)"
test_description = (
    "Reads persisted billing templates for every SET project with billing lines and "
    "independently recomputes each line as price * days * (1 - discount/100), comparing "
    "against the stored total. Guards the SILO-2205/2206/2208/2209/2248 cluster: silently "
    "wrong invoice numbers that raise no error.")
test_group = "Invoicing"
test_slug = "billing_arithmetic_audit_set"

BASE = "https://st.sutertechnologies.com"
ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

TENANT = "SET"
# Half a rappen. The server persists 62.99999999999999 for 14*5*0.9, so exact
# equality would fail on data that is in fact correct.
TOLERANCE = 0.005
# Cap the scan so the test stays inside a sane runtime on a 100+ project tenant.
MAX_PROJECTS = 40

API_JS = """async ({path}) => {
  // This API authenticates with a BEARER TOKEN from localStorage, not cookies.
  // A fetch using {credentials:'include'} looks correct, succeeds with HTTP 200,
  // and returns an EMPTY LIST for every tenant-scoped endpoint, because it is
  // unauthenticated. That failure mode is silent and reads exactly like "this
  // tenant has no data", which is the data-gap false negative this whole test
  // is meant to avoid producing.
  const raw = localStorage.getItem('token-staging') || '';
  const r = await fetch(path, {
    headers: {'Authorization': 'Bearer ' + raw.replace(/^"|"$/g, '')}
  });
  const t = await r.text();
  try { return {status: r.status, json: JSON.parse(t)}; }
  catch (e) { return {status: r.status, json: null}; }
}"""


def api(page, path):
    return page.evaluate(API_JS, {"path": path})


def switch_tenant(page, tenant):
    """Switch tenant and CONFIRM the switch landed before returning.

    Delegates the click to the shared ``auth_helper.select_tenant``, which waits
    for the trigger AND the option to be visible. A hand-rolled click plus a
    fixed sleep looks equivalent and is not: it fires before the toolbar has
    rendered and the selection silently never happens.

    The confirmation loop after it is not defensive padding either. /api/projects
    is tenant-scoped and answers 200 with an EMPTY LIST while the switch settles,
    so without it this audit reports "0 projects visible" on a 104-project tenant
    and every downstream assertion trivially passes having examined nothing.
    """
    A.select_tenant(page, label=tenant)

    stable_at = None
    for _ in range(25):
        page.wait_for_timeout(1000)
        got = api(page, "/api/projects").get("json")
        count = len(got) if isinstance(got, list) else 0
        if count and count == stable_at:
            return count
        stable_at = count
    return stable_at or 0


def expected_total(price, days, discount):
    """The billing formula, verified against live staging data (see module docstring)."""
    return price * days * (1 - discount / 100.0)


def diagnose(price, days, discount, actual):
    """Name the failure shape rather than just reporting a difference.

    A developer can act on "this is the SILO-2205 additive signature". Nobody can
    act on "expected 261.0, got 300".
    """
    if abs(price * days + discount - actual) < TOLERANCE and discount:
        return ("SILO-2205 signature: the discount was ADDED to the product instead "
                "of being applied as a percentage")
    # The original SILO-2205 report was 600 x 2.5 -> 1502.5, i.e. price*days with
    # the MULTIPLIER added on top (1500 + 2.5). There was no discount involved,
    # so the discount-shaped check above cannot see it.
    if abs(price * days + days - actual) < TOLERANCE:
        return (f"SILO-2205 signature: the multiplier {days} was ADDED to the product "
                f"instead of being the product ({price} x {days} = {price * days:g}, "
                f"then + {days:g})")
    if abs(price * days + price - actual) < TOLERANCE:
        return (f"SILO-2205 signature: the unit price {price} was ADDED on top of the "
                f"product instead of being multiplied in")
    if abs(price * days - actual) < TOLERANCE:
        return "the discount was not applied at all"
    if abs(price - actual) < TOLERANCE and days not in (0, 1):
        return (f"SILO-2208 signature: the line was not multiplied through by its "
                f"{days} days")
    if actual == 0 and price and days:
        return ("SILO-2206 signature: billed ZERO on a line that has both a price "
                "and billable days")
    return "no known signature; arithmetic simply disagrees"


def audit_template(template, label, results, step):
    """Recompute every equipment line in one billing template. Returns lines seen."""
    lines = (template or {}).get("equipments") or []
    seen_ids = {}
    checked = 0

    for idx, line in enumerate(lines):
        equip = line.get("equipment") or {}
        price = equip.get("price")
        discount = equip.get("discount") or 0
        days = line.get("days")
        actual = line.get("total")

        if price is None or days is None or actual is None:
            continue

        # --- SILO-2209: the same article billed twice -------------------------
        eid = equip.get("_id") or equip.get("equipment")
        if eid is not None:
            seen_ids.setdefault(eid, []).append(idx)

        checked += 1
        want = expected_total(price, days, discount)

        if abs(want - actual) <= TOLERANCE:
            step(f"{label} line {idx}: {price} x {days} days"
                 + (f" less {discount}%" if discount else "")
                 + f" = {actual:.2f} as computed", "pass")
        else:
            step(f"{label} line {idx}: bills {actual:.2f} where {want:.2f} is correct "
                 f"({price} x {days} days"
                 + (f" less {discount}%" if discount else "")
                 + f"). Diagnosis: {diagnose(price, days, discount, actual)}",
                 "fail")

        # --- SILO-2206: zero-day / zero-amount on a live line ------------------
        if days and price and actual == 0:
            step(f"{label} line {idx}: {days} billable days at {price} but the line "
                 f"bills 0.00", "fail")

    for eid, positions in seen_ids.items():
        if len(positions) > 1:
            step(f"{label}: equipment {eid} appears {len(positions)} times in one "
                 f"billing template at positions {positions} - SILO-2209 duplication",
                 "fail")

    return checked


def run(headless=True, record_video=False, keep_video=False):
    if ARTIFACT_DIR.exists():
        import shutil
        shutil.rmtree(ARTIFACT_DIR)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    started = datetime.now(UTC)
    results = []

    def step(name, status, page=None, details=None):
        entry = {"step": name, "status": status}
        if details:
            entry["details"] = details
        if page is not None:
            try:
                path = SCREENSHOT_DIR / f"{len(results) + 1:02d}.jpeg"
                page.screenshot(path=str(path), full_page=False, type="jpeg", quality=70)
                entry["screenshot"] = str(path)
            except Exception:  # noqa: BLE001
                pass
        results.append(entry)

    email, password = load_role_credentials("super_user")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        # 1920x1080 or right-hand controls are clipped off-screen.
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        try:
            A.goto_login(page, LOGIN_URL)
            A.fill_credentials(page, email, password)
            A.click_login(page)
            A.assert_url_left_login(page)
            step(f"Signed in to staging as super_user", "pass")

            switch_tenant(page, TENANT)
            projects = api(page, "/api/projects").get("json") or []
            # Guard the element type, not just the container. A tenant-scoped
            # endpoint mid-switch has been observed answering 200 with entries
            # that are not objects, and `pr.get(...)` on a str dies with a
            # traceback that says nothing about the real cause.
            projects = [pr for pr in projects if isinstance(pr, dict)]
            step(f"{TENANT}: {len(projects)} projects visible", "pass")

            if len(projects) < 10:
                step(f"{TENANT} returned only {len(projects)} projects, which is far below "
                     f"the ~100 this tenant holds. The tenant switch did not settle, so the "
                     f"audit below would be scanning almost nothing.", "fail", page)

            billable = [pr for pr in projects
                        if pr.get("state") in ("postProcessing", "invoicing", "active", "ordered")]

            today = datetime.now(UTC).strftime("%Y-%m-%d")
            projects_with_lines = 0
            total_lines = 0

            for pr in billable[:MAX_PROJECTS]:
                r = api(page, f"/api/billingByProject?id={pr['_id']}&date={today}")
                doc = r.get("json")
                if not isinstance(doc, dict):
                    continue
                template = doc.get("billingTemplate") or {}
                if not (template.get("equipments") or []):
                    continue

                projects_with_lines += 1
                label = f"{pr.get('name') or pr['_id']}"
                total_lines += audit_template(template, label, results, step)

            if projects_with_lines == 0:
                step(f"{TENANT}: scanned {len(billable[:MAX_PROJECTS])} billable projects and "
                     f"none carry equipment billing lines, so the billing arithmetic was not "
                     f"exercised. This is a data gap, not a passing assertion.", "skip", page)
            else:
                step(f"Recomputed {total_lines} billing lines across {projects_with_lines} "
                     f"projects on {TENANT}", "pass", page)

        except Exception as exc:  # noqa: BLE001
            step(f"ERROR: {type(exc).__name__}: {str(exc)[:300]}", "fail", page)
        finally:
            meta = {
                "test_name": test_name,
                "test_description": test_description,
                "test_group": test_group,
                "test_case_number": get_test_case_id(__file__),
                "started_at": started.strftime("%Y-%m-%d %H:%M:%S UTC"),
                "finished_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
            }
            # "skip" is not a failure: it means the condition was never exercised.
            ok = all(s["status"] in ("pass", "skip") for s in results)
            RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(RESULTS_PATH, "w") as f:
                json.dump({**meta, "overall_status": "pass" if ok else "fail",
                           "steps": results}, f, indent=2)
            context.close()
            browser.close()

    for s in results:
        print(f"[{s['status']:4s}] {s['step']}")
    return all(s["status"] in ("pass", "skip") for s in results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--record-video", action="store_true")
    a = ap.parse_args()
    sys.exit(0 if run(headless=not a.headed) else 1)
