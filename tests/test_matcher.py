"""Phase 2 acceptance checks: T2.1 - T2.7. Run from the project root."""
import json
import sys

import catalog
import config
import interpreter
import matcher
from app import app
from interpreter import Intent

# These suites test the deterministic core, so they must never touch the
# network. A real key in .env would otherwise make every case a live call.
config.LLM_API_KEY = ""

ok = True


def check(label, condition, detail=""):
    global ok
    if not condition:
        ok = False
    print(f"[{'PASS' if condition else 'FAIL'}] {label}" + (f"  ({detail})" if detail else ""))


def show(label, payload):
    print(f"\n----- {label} -----")
    print(json.dumps(payload, indent=2, ensure_ascii=False))


orgs = catalog.load()

# ---------- T2.1 keyword interpreter ----------
print("== T2.1 interpreter ==")
i = interpreter.keyword_interpret("little fridge from my dorm")
check("fridge -> appliances", i.category == "appliances", i.category)
check("item is the matched phrase", i.item == "fridge", i.item)

i = interpreter.keyword_interpret("two bags of winter coats and paperback novels")
check("coats -> clothing", i.category == "clothing", i.category)
check("quantity read as 2", i.quantity == 2, str(i.quantity))

i = interpreter.keyword_interpret("Stained king mattress, springs are shot.")
check("mattress -> mattresses", i.category == "mattresses", i.category)
check("'shot' reads as broken", i.condition == "broken", i.condition)

i = interpreter.keyword_interpret("a box of mystery objects")
check("unknown category, not a guess", i.category == "unknown", i.category)

for weird in ["", "   ", "?!?!", "x" * 5000, "🛋️🛋️🛋️"]:
    try:
        out = interpreter.keyword_interpret(weird)
        good = out.category in set(interpreter.CATEGORIES) | {"unknown"}
    except Exception as exc:  # noqa: BLE001
        good = False
        out = exc
    check(f"never raises on {type(weird).__name__}/{len(weird)} chars", good)

# ---------- T2.2 hard filter ----------
print("\n== T2.2 hard filter ==")
fridge = interpreter.keyword_interpret(
    "Working mini-fridge, clean but scuffed. I need someone to pick it up."
)
matches, rejections = matcher.match(orgs, fridge, "pickup")
check("fridge + pickup -> exactly second_home",
      [m.org.org_id for m in matches] == ["second_home"],
      str([m.org.org_id for m in matches]))
hl = [r for r in rejections if r.org.org_id == "harbor_light"]
check("harbor_light rejected for logistics",
      len(hl) == 1 and hl[0].reason == "logistics",
      hl[0].reason if hl else "missing")

# D8 hardening: misclassified mattress must still trip the exclusion
mislabelled = Intent(item="mattress", category="furniture", condition="unknown",
                     keywords=["mattress", "stained", "king"], quantity=1)
_, mis_rejections = matcher.match(orgs, mislabelled, "dropoff")
sh = [r for r in mis_rejections if r.org.org_id == "second_home"]
check("D8: furniture-labelled mattress still excluded by second_home",
      len(sh) == 1 and sh[0].reason == "excluded",
      f"{sh[0].reason}/{sh[0].detail}" if sh else "survived (BAD)")

car_seat = Intent(item="car seat", category="baby_gear", condition="unknown",
                  keywords=["car", "seat"], quantity=1)
_, cs_rejections = matcher.match(orgs, car_seat, "dropoff")
sh = [r for r in cs_rejections if r.org.org_id == "second_home"]
check("car seat excluded by second_home",
      len(sh) == 1 and sh[0].reason == "excluded", sh[0].detail if sh else "survived")

# ---------- T2.3 determinism + cap ----------
print("\n== T2.3 rank ==")
books = interpreter.keyword_interpret("paperback novels and books")
first = matcher.match(orgs, books, "dropoff")[0]
second = matcher.match(orgs, books, "dropoff")[0]
check("same input -> identical order",
      [m.org.org_id for m in first] == [m.org.org_id for m in second])
check("never more than 2", len(first) <= 2, str(len(first)))

# ---------- T2.5 API ----------
print("\n== T2.5 POST /match ==")
client = app.test_client()


def post(text, logistics):
    return client.post("/match", json={"text": text, "logistics": logistics})


r = post("Working mini-fridge, clean but scuffed. I need someone to pick it up.", "pickup")
data = r.get_json()
check("valid request -> 200", r.status_code == 200, str(r.status_code))
check("one card", len(data["cards"]) == 1, str(len(data["cards"])))
check("empty state is null", data["empty"] is None)
check("interpretation echoed back", data["interpreted"]["category"] == "appliances")

check("empty text -> 400", post("", "pickup").status_code == 400)
check("whitespace text -> 400", post("   ", "pickup").status_code == 400)
check("bad logistics -> 400", post("a fridge", "carrier-pigeon").status_code == 400)
check("over-long text -> 400", post("x" * 1200, "pickup").status_code == 400)

# ---------- T2.7 demo cases ----------
print("\n== T2.7 demo cases ==")
case1 = post("Working mini-fridge, clean but scuffed. I need someone to pick it up.", "pickup").get_json()
case2 = post("Two bags of winter coats and some paperback novels. I can drop them off.", "dropoff").get_json()
case3 = post("Stained king mattress, springs are shot.", "dropoff").get_json()

show("CASE 1 · mini-fridge + pickup", case1)
show("CASE 2 · coats + books, drop-off", case2)
show("CASE 3 · stained mattress", case3)

check("case 1 -> Second Home", case1["cards"] and case1["cards"][0]["org_id"] == "second_home")
check("case 1 card mentions pickup days",
      any("Tue/Thu" in line for line in case1["cards"][0]["how"]))
check("pickup details are under 'how', not 'why'",
      not any("Pickup" in line for line in case1["cards"][0]["why"]))
check("case 1 card has a phone number", case1["cards"][0]["contact"] == "555-0142")
check("case 2 -> Harbor Light", case2["cards"] and case2["cards"][0]["org_id"] == "harbor_light")
check("case 3 -> no cards", case3["cards"] == [])
check("case 3 explains itself", bool(case3["empty"]) and len(case3["empty"]["lines"]) > 0)
check("case 3 names the mattress exclusions",
      any("exclude mattresses" in line for line in case3["empty"]["lines"]))
check("case 3 says nothing takes mattresses",
      any("Nothing on our list takes mattresses" in line for line in case3["empty"]["lines"]))

# The empty state must not claim "nothing takes it" when something does.
broken = post("Broken microwave, and I need it picked up.", "pickup").get_json()
check("broken appliance + pickup -> no cards", broken["cards"] == [])
check("...but does NOT claim nothing takes appliances",
      not any("Nothing on our list takes appliances" in line
              for line in broken["empty"]["lines"]),
      str(broken["empty"]["lines"]))

print()
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
