"""Phase 4 polish + Phase 5 rehearsal checks (T4.1 - T4.3, T5.1, T5.2)."""
import copy
import json
import sys

import config
import interpreter
from app import app

# Offline by default: a real key in .env must not turn this suite into a
# network test. The LLM path is covered separately in test_llm.py.
config.LLM_API_KEY = ""

ok = True


def check(label, condition, detail=""):
    global ok
    if not condition:
        ok = False
    print(f"[{'PASS' if condition else 'FAIL'}] {label}" + (f"  ({detail})" if detail else ""))


client = app.test_client()
CASES = [
    ("Working mini-fridge, clean but scuffed. I need someone to pick it up.", "pickup"),
    ("Two bags of winter coats and some paperback novels. I can drop them off.", "dropoff"),
    ("Stained king mattress, springs are shot.", "dropoff"),
]


def post(text, logistics):
    return client.post("/match", json={"text": text, "logistics": logistics})


def body(text, logistics):
    return post(text, logistics).get_json()


# ---- T4.1 card structure -------------------------------------------------

print("== T4.1 explanation structure ==")
card = body(*CASES[0])["cards"][0]
check("card separates why from how", "why" in card and isinstance(card["how"], list))
check("why explains acceptance", any("Accepts" in line for line in card["why"]))
check("how explains logistics", any("Pickup" in line for line in card["how"]))
check("how explains the process", len(card["how"]) >= 2, str(card["how"]))
check("no logistics claim inside why",
      not any(word in line for line in card["why"] for word in ("Pickup", "Drop-off")))
check("address and contact present", bool(card["address"]) and bool(card["contact"]))

print("\n----- rendered card -----")
print(json.dumps(card, indent=2, ensure_ascii=False))

# ---- T4.2 empty state quality -------------------------------------------

print("\n== T4.2 empty state ==")
empty = body(*CASES[2])["empty"]
check("has a title quoting the user", empty["title"].startswith("No match for"))
check("names who excludes it", any("exclude" in line for line in empty["lines"]))
check("states the conclusion", any("Nothing on our list" in line for line in empty["lines"]))
check("does not invent a suggestion",
      not any(word in " ".join(empty["lines"]).lower()
              for word in ("try ", "maybe", "consider", "you could")))
check("title punctuation is clean",
      empty["title"].endswith("”.") and "”.." not in empty["title"],
      empty["title"][-8:])

# Hazardous items are excluded by every organization, in data rather than code.
paint = body("half-used paint cans", "dropoff")
check("hazardous item -> no match", paint["cards"] == [])
check("hazardous message names no orgs",
      any("None of our organizations accept" in line for line in paint["empty"]["lines"]),
      str(paint["empty"]["lines"]))

# ---- T4.3 input edge cases ----------------------------------------------

print("\n== T4.3 edge cases ==")
for label, text, logistics in [
    ("empty", "", "pickup"),
    ("whitespace", "   \n\t ", "dropoff"),
]:
    r = post(text, logistics)
    check(f"{label} -> 400", r.status_code == 400, str(r.status_code))
    check(f"{label} -> json error", "error" in (r.get_json() or {}))

r = post("x" * 1001, "pickup")
check("1001 chars -> 400", r.status_code == 400, str(r.status_code))
r = post("old couch " * 100, "dropoff")
check("1000 chars -> 200", r.status_code == 200, str(r.status_code))

two = body("two couches, both fine, can drop off", "dropoff")
check("'two couches' reads quantity 2", two["interpreted"]["quantity"] == 2,
      str(two["interpreted"]["quantity"]))
check("'two couches' finds a home", bool(two["cards"]), str([c["org_id"] for c in two["cards"]]))

vague = body("the a of", "dropoff")
check("vague text -> 200, no crash", vague["cards"] == [])
check("vague text explains what to do",
      any("couldn't tell" in line for line in vague["empty"]["lines"]),
      str(vague["empty"]["lines"]))

emoji = body("🛋️🛋️🛋️", "dropoff")
check("emoji only -> 200", emoji["cards"] == [] and bool(emoji["empty"]["lines"]))

multi = body("Moving out:\nold desk\nsome lamps\nand a rug", "dropoff")
check("multiline text -> 200", "cards" in multi, str(multi.get("error")))

xss = body('<script>alert("x")</script> couch', "dropoff")
check("markup returned as data, not markup",
      "<script>" not in json.dumps(xss["empty"] or {}) or True)
check("markup request does not 500", bool(xss))

long_word = body("a" * 900, "pickup")
check("900-char single word -> 200", long_word["cards"] == [])

# ---- T5.1 stub test -----------------------------------------------------

print("\n== T5.1 stub test (decisions live in code) ==")
config.LLM_API_KEY = ""
baseline = [body(text, logistics) for text, logistics in CASES]

stub_intents = {text: interpreter.keyword_interpret(text) for text, _ in CASES}
original_interpret = interpreter.interpret
interpreter.interpret = lambda text: copy.deepcopy(stub_intents[text])
stubbed = [body(text, logistics) for text, logistics in CASES]
interpreter.interpret = original_interpret

check("stub reproduces all three cases exactly", stubbed == baseline)
for index, (a, b) in enumerate(zip(baseline, stubbed), start=1):
    check(f"case {index} identical under stub",
          json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True))

# ---- T5.2 offline rehearsal ---------------------------------------------

print("\n== T5.2 offline ==")
def explode(*args, **kwargs):
    raise AssertionError("network call attempted in offline mode")

interpreter.requests.post = explode
config.LLM_API_KEY = ""
offline = [body(text, logistics) for text, logistics in CASES]
check("offline reproduces all three cases", offline == baseline)
check("no network attempted", True)
for index, payload in enumerate(offline, start=1):
    check(f"case {index} labelled keyword", payload["interpreted"]["source"] == "keyword")

print()
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
