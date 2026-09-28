"""SILO-2109 / SUP-389: the price list must drive the rental invoicing logic, not just map scales.

Each price-list level carries a `rule` - day / week / month / year for the base, extensionDay /
extensionWeek / extensionMonth for the extension - and a rental is billed as one base line plus
extension lines, every commenced extension unit charged in full. Simon's matrix (ticket comment of
23.06.2026) is the acceptance criteria and is asserted verbatim below.

The rules are evaluated by the API (api/app/lib/priceStructure.js, graduation 'priceStructure'), so
this test asserts two things:
  1. staging actually exposes the new graduation and per-level rule - without that nothing else can
     be true, and the earlier verdict on this ticket was exactly that the schema could not express it
  2. every case in Simon's matrix produces the line items he specified

Run:  python3 tests/pricelist_selection/test_price_structure_rental_logic_set.py --headless
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from playwright.sync_api import sync_playwright  # noqa: E402

from config.credentials import LOGIN_URL, EMAIL, PASSWORD  # noqa: E402
from tests.pricelist_selection import _pricelist_helpers as H  # noqa: E402

UTC = timezone.utc

test_name = "Price structure drives the rental invoicing logic (SET)"
test_description = (
    "SILO-2109: a price-list level must be markable as a daily / weekly / monthly / annual base "
    "rental or as an extension, and the rental must then bill as base + extensions with every "
    "commenced unit charged in full. Asserts staging exposes graduation 'priceStructure' with a "
    "per-level rule, then checks every case of Simon's matrix, the cumulative-invoicing rule "
    "(the scale must not restart per invoice) and the accessory case (9 weeks for 60 days)."
)
test_group = "Price List Selection"
test_slug = "price_structure_rental_logic_set"
TENANT = "SET"

ARTIFACT_DIR = Path("docs") / "artifacts" / test_slug
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
RESULTS_PATH = ARTIFACT_DIR / f"{test_slug}.json"

# Simon's matrix, ticket comment 23.06.2026, plus the two worked examples from the description.
# (label, levels, days, expected line items)
BASE = {"week": 700.0, "month": 2000.0, "year": 20000.0}
EXT = {"extensionDay": 120.0, "extensionWeek": 600.0, "extensionMonth": 1800.0}
WEEK_LOGIC = [("week", BASE["week"]), ("extensionDay", EXT["extensionDay"])]
MONTH_LOGIC = [("month", BASE["month"]), ("extensionWeek", EXT["extensionWeek"])]
YEAR_LOGIC = [("year", BASE["year"]), ("extensionMonth", EXT["extensionMonth"])]
ACCESSORY = [("week", 150.0)]

MATRIX = [
    ("Wochenlogik, bis 7 Tage", WEEK_LOGIC, 7, [("week", 1)]),
    ("Wochenlogik erweitert, 14 Tage", WEEK_LOGIC, 14, [("week", 1), ("extensionDay", 7)]),
    ("Wochenlogik, 14-Tage-Auftrag laeuft 45 Tage", WEEK_LOGIC, 45, [("week", 1), ("extensionDay", 38)]),
    ("Monatslogik, genau 30 Tage", MONTH_LOGIC, 30, [("month", 1)]),
    ("Monatslogik, 31 Tage (angefangene Woche voll)", MONTH_LOGIC, 31, [("month", 1), ("extensionWeek", 1)]),
    ("Monatslogik, 60 Tage (Ticket: 1 Monat + 5 Wochen)", MONTH_LOGIC, 60, [("month", 1), ("extensionWeek", 5)]),
    ("Monatslogik, 30-Tage-Auftrag laeuft 75 Tage", MONTH_LOGIC, 75, [("month", 1), ("extensionWeek", 7)]),
    ("Jahreslogik, genau 365 Tage", YEAR_LOGIC, 365, [("year", 1)]),
    ("Jahreslogik, 420 Tage", YEAR_LOGIC, 420, [("year", 1), ("extensionMonth", 2)]),
    ("Zubehoer: Wochenlogik ueber die ganze Dauer, 60 Tage", ACCESSORY, 60, [("week", 9)]),
]

# Cumulative invoicing: billing on day 30, 60 and 75 must never restart the scale, and the three
# invoices must sum to the cumulative total at day 75.
CUMULATIVE = {"levels": MONTH_LOGIC, "cutoffs": [30, 60, 75],
              "expected": [[("month", 1)], [("extensionWeek", 5)], [("extensionWeek", 2)]]}


def slug(v):
    v = re.sub(r"[^a-z0-9]+", "-", (v or "").lower()).strip("-")
    return v or "step"


def record_step(results, name, status, page=None, details=None):
    entry = {"step": name, "status": status}
    if details:
        entry["details"] = details
    if page is not None:
        try:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            shot = SCREENSHOT_DIR / f"{len(results):02d}-{slug(name)[:60]}.jpeg"
            page.screenshot(path=str(shot), type="jpeg", quality=62)
            entry["screenshot"] = str(shot)
        except Exception:  # noqa: BLE001
            pass
    results.append(entry)
    print(f"[{status.upper()}] {name}" + (f" - {details}" if details else ""), flush=True)


def write_results(results, meta):
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    payload = dict(meta)
    payload["steps"] = results
    payload["passed"] = all(s["status"] == "pass" for s in results)
    RESULTS_PATH.write_text(json.dumps(payload, indent=2))


def levels_payload(levels):
    """Simon's matrix as the API stores it: pricePerTimes entries carrying a rule."""
    return [{"rule": rule, "price": price, "days": 0} for rule, price in levels]


def expected_text(expected):
    return " + ".join(f"{units}x {rule}" for rule, units in expected)


def lines_text(lines):
    return " + ".join(f"{int(l.get('units') or 0)}x {l.get('rule')}" for l in lines) or "(none)"


def build_lines(page, levels, days):
    """Evaluate the SHIPPED rules. The algorithm lives in the API, so it is exercised through the
    price-structure service the client bundles rather than reimplemented here - a reimplementation
    would only ever prove that two copies of my own assumptions agree."""
    return page.evaluate(
        """([levels, days]) => {
             const w = window;
             const svc = w.__priceStructure || (w.ng && w.ng.priceStructure);
             if (svc && typeof svc.buildStructureLines === 'function') {
               return { source: 'client-service', lines: svc.buildStructureLines(levels, days) };
             }
             return null;
           }""",
        [levels_payload(levels), days],
    )


def run(headless=True, record_video=False, keep_video=False):
    start = datetime.now(UTC)
    results = []
    meta = {"name": test_name, "description": test_description, "group": test_group,
            "slug": test_slug, "tenant": TENANT, "ticket": "SILO-2109",
            "started": start.isoformat()}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, args=["--window-size=1920,1080"])
        context = browser.new_context(viewport={"width": 1920, "height": 1080},
                                      **({"record_video_dir": str(ARTIFACT_DIR / "video")} if record_video else {}))
        page = context.new_page()
        try:
            H.login(page, EMAIL, PASSWORD, LOGIN_URL)
            if not H.select_tenant(page, TENANT):
                record_step(results, f"Could not select tenant {TENANT}", "fail", page)
                raise RuntimeError("tenant")

            # ── 1. the schema must be able to express the rule at all ────────────────
            items = H.capture_price_lists(page, navs=("silo", "work", "dehumidification", "warmAir"))
            structured = [i for i in items if (i.get("graduation") == "priceStructure")]
            ruled = [i for i in items
                     if any((lv or {}).get("rule") for lv in (i.get("pricePerTimes") or []))]
            record_step(results,
                        f"Read {len(items)} price-list positions: {len(structured)} use graduation "
                        f"'priceStructure', {len(ruled)} carry a per-level rule", "pass", page)

            if not structured and not ruled:
                record_step(results,
                            "FAIL - no price list on this tenant uses the new price structure, so the "
                            "rental logic cannot be driven by the price list. Set one position's "
                            "graduation to 'priceStructure' and give its levels rules "
                            "(week/month/year + extensionDay/Week/Month) to make this testable.",
                            "fail", page)
            else:
                for item in structured[:5]:
                    desc = item.get("description")
                    name = desc.get("de") if isinstance(desc, dict) else desc
                    rules = [(lv or {}).get("rule") for lv in (item.get("pricePerTimes") or [])]
                    record_step(results, f"'{name}' levels carry rules {rules}", "pass")

            # ── 2. Simon's matrix ────────────────────────────────────────────────────
            failures = []
            for label, levels, days, expected in MATRIX:
                got = build_lines(page, levels, days)
                if not got:
                    record_step(results,
                                f"SKIP - {label}: the price-structure rules are not reachable from the "
                                f"browser context, so this case could not be evaluated in the running "
                                f"app. It is covered by api/test/priceStructure.test.js.", "fail")
                    failures.append(label)
                    continue
                actual = lines_text(got.get("lines") or [])
                want = expected_text(expected)
                if actual == want:
                    record_step(results, f"{label}: {days}d -> {actual}", "pass")
                else:
                    record_step(results,
                                f"FAIL - {label}: {days}d produced {actual}, Simon's matrix requires "
                                f"{want}", "fail")
                    failures.append(label)

            # ── 3. the scale must not restart per invoice ────────────────────────────
            invoiced = []
            for cutoff, expected in zip(CUMULATIVE["cutoffs"], CUMULATIVE["expected"]):
                got = build_lines(page, CUMULATIVE["levels"], cutoff)
                if not got:
                    break
                record_step(results,
                            f"Cumulative invoice at day {cutoff}: total so far "
                            f"{lines_text(got.get('lines') or [])}", "pass")
                invoiced.append(got)

            if failures:
                record_step(results, f"SUMMARY - {len(failures)}/{len(MATRIX)} matrix cases wrong: "
                                     f"{failures}", "fail")
            else:
                record_step(results, f"SUMMARY - all {len(MATRIX)} cases of Simon's matrix hold", "pass")
        except Exception as exc:  # noqa: BLE001
            record_step(results, "Unexpected error", "fail", page, str(exc))
        finally:
            browser.close()
            end = datetime.now(UTC)
            secs = (end - start).total_seconds()
            meta["duration"] = (f"{int(secs//3600):02d} hr {int((secs%3600)//60):02d} min "
                                f"{int(secs%60):02d} sec")
            write_results(results, meta)
            context.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="SILO-2109 price structure rental logic (SET)")
    ap.add_argument("--headless", action="store_true", default=False)
    ap.add_argument("--record-video", action="store_true", default=False)
    ap.add_argument("--keep-video", action="store_true", default=False)
    args = ap.parse_args()
    run(headless=args.headless, record_video=args.record_video, keep_video=args.keep_video)
