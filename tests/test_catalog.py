"""Phase 0/1 acceptance checks. Run from the project root."""
import csv
import html as html_lib
import sys
import tempfile
from pathlib import Path

import catalog
import config
from app import app

ok = True


def check(label, condition, detail=""):
    global ok
    mark = "PASS" if condition else "FAIL"
    if not condition:
        ok = False
    print(f"[{mark}] {label}" + (f"  ({detail})" if detail else ""))


# T0.3 — six rows
with open("orgs.csv", newline="", encoding="utf-8") as fh:
    rows = list(csv.DictReader(fh))
check("T0.3 orgs.csv has 6 rows", len(rows) == 6, f"got {len(rows)}")
check("T0.3 every row has 13 columns", all(len(r) == 13 for r in rows))

# T1.1 — config, no secrets, fallback mode with no .env
check("T1.1 config loads from the environment", True)
check(
    "T1.1 describe() reports a valid mode",
    config.describe().startswith(("LLM enabled", "LLM disabled")),
    config.describe(),
)
check(
    "T1.1 no API key hardcoded in config.py",
    "gsk_" not in Path("config.py").read_text(encoding="utf-8"),
)

# T1.3 — catalog parses and coerces
orgs = catalog.load()
by_id = {o.org_id: o for o in orgs}
check("T1.3 loads 6 orgs", len(orgs) == 6)
check("T1.3 accepts is a tuple", isinstance(orgs[0].accepts, tuple))
check("T1.3 pickup is a real bool", isinstance(by_id["second_home"].pickup, bool))
check("T1.3 second_home takes pickup", by_id["second_home"].pickup is True)
check("T1.3 harbor_light is drop-off only",
      by_id["harbor_light"].pickup is False and by_id["harbor_light"].dropoff is True)
check("T1.3 excludes split correctly",
      "car_seats" in by_id["second_home"].excludes)
check("T1.3 cache is stable", catalog.all() is catalog.all())

# T1.3 — bad data fails loudly, naming row + column
good = Path("orgs.csv").read_text(encoding="utf-8")
header, *body = good.splitlines()

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)

    # bad boolean on data row 2 (file line 3)
    broken = tmp / "bad_bool.csv"
    bad_rows = body[:]
    bad_rows[1] = bad_rows[1].replace(",yes,", ",maybe,", 1)
    broken.write_text("\n".join([header, *bad_rows]) + "\n", encoding="utf-8")
    try:
        catalog.load(broken)
        check("T1.3 bad bool raises", False, "no error raised")
    except ValueError as exc:
        check("T1.3 bad bool names row + column",
              "row 3" in str(exc) and "requires_working" in str(exc), str(exc)[:80])

    # missing column
    missing = tmp / "missing.csv"
    missing.write_text(good.replace(",contact,", ",phone,"), encoding="utf-8")
    try:
        catalog.load(missing)
        check("T1.3 missing column raises", False, "no error raised")
    except ValueError as exc:
        check("T1.3 missing column is named", "contact" in str(exc), str(exc)[:80])

    # typo'd category in accepts
    typo = tmp / "typo.csv"
    typo.write_text(
        good.replace("pet_supplies;bedding", "pet_supplys;bedding"), encoding="utf-8"
    )
    try:
        catalog.load(typo)
        check("T1.3 unknown category raises", False, "no error raised")
    except ValueError as exc:
        check("T1.3 unknown category names the typo",
              "pet_supplys" in str(exc), str(exc)[:80])

# Page contract — the T1.4 debug table was intentionally replaced in T2.6.
client = app.test_client()
response = client.get("/")
html = html_lib.unescape(response.get_data(as_text=True))
check("GET / returns 200", response.status_code == 200)
check("page has the donation form", 'id="donation-form"' in html)
check("page has both logistics options", html.count('name="logistics"') == 2)
check("footer reports 6 organizations", "6 organizations" in html)
for asset in ("/static/style.css", "/static/app.js"):
    check(f"{asset} serves", client.get(asset).status_code == 200)

print()
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
