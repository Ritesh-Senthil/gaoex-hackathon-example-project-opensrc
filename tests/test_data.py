"""Data invariants the matcher and the three demo cases depend on.

Run from the project root: PYTHONPATH=. python verify_data.py
"""
import sys

import catalog
from taxonomy import CATEGORIES

ok = True


def check(label, condition, detail=""):
    global ok
    if not condition:
        ok = False
    print(f"[{'PASS' if condition else 'FAIL'}] {label}" + (f"  ({detail})" if detail else ""))


orgs = catalog.load()
by_id = {o.org_id: o for o in orgs}

print("== Claim 1: Harbor Light takes appliances but is drop-off only ==")
hl = by_id["harbor_light"]
check("harbor_light accepts appliances", "appliances" in hl.accepts, str(hl.accepts))
check("harbor_light does NOT offer pickup", hl.pickup is False)
check("harbor_light DOES offer drop-off", hl.dropoff is True)

print("\n== Claim 2: Second Home is the only pickup+appliances org ==")
sh = by_id["second_home"]
check("second_home accepts appliances", "appliances" in sh.accepts, str(sh.accepts))
check("second_home offers pickup", sh.pickup is True)
check("second_home offers drop-off", sh.dropoff is True)
pickup_and_appliances = [
    o.org_id for o in orgs if o.pickup and "appliances" in o.accepts
]
check(
    "exactly one org is pickup + appliances",
    pickup_and_appliances == ["second_home"],
    str(pickup_and_appliances),
)
check(
    "harbor_light is the only other appliances org, and it is drop-off only",
    sorted(o.org_id for o in orgs if "appliances" in o.accepts)
    == ["harbor_light", "second_home"],
    str(sorted(o.org_id for o in orgs if "appliances" in o.accepts)),
)

print("\n== Claim 3: exclusion tokens ==")
check("second_home excludes mattresses", "mattresses" in sh.excludes, str(sh.excludes))
check("second_home excludes car_seats", "car_seats" in sh.excludes)
check("second_home excludes hazardous", "hazardous" in sh.excludes)

print("\n== Demo-case prerequisites ==")
check(
    "no org accepts the 'mattresses' category (demo 3 must fail cleanly)",
    all("mattresses" not in o.accepts for o in orgs),
)
check(
    "orgs excluding mattresses exist, so demo 3 can explain itself",
    [o.org_id for o in orgs if "mattresses" in o.excludes] != [],
    str([o.org_id for o in orgs if "mattresses" in o.excludes]),
)
check(
    "exactly two orgs offer pickup (keeps the hard filter meaningful)",
    [o.org_id for o in orgs if o.pickup] == ["second_home", "bridgeport_school"],
    str([o.org_id for o in orgs if o.pickup]),
)
check(
    "harbor_light accepts the coats/books demo (demo 2)",
    {"clothing", "books_media"} <= set(hl.accepts),
)

print("\n== Structural invariants ==")
check("6 orgs", len(orgs) == 6, str(len(orgs)))
check("unique org_ids", len(by_id) == len(orgs))
check("unique names", len({o.name for o in orgs}) == len(orgs))
for org in orgs:
    check(f"{org.org_id}: accepts ⊆ taxonomy", set(org.accepts) <= set(CATEGORIES), str(org.accepts))
    check(f"{org.org_id}: offers at least one logistics", org.pickup or org.dropoff)
    check(f"{org.org_id}: has contact/address/process",
          all([org.contact, org.address, org.process]))
    if org.pickup:
        check(f"{org.org_id}: pickup has a note", bool(org.pickup_note))
    if org.dropoff:
        check(f"{org.org_id}: drop-off has a note", bool(org.dropoff_note))
    if org.requires_working:
        check(f"{org.org_id}: requires_working has a condition note", bool(org.condition_note))

print()
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
