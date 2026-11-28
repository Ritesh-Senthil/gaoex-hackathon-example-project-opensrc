"""Phase 3 acceptance checks (T3.1 - T3.4) with a fake provider.

No API key is needed: requests.post is stubbed so the whole LLM path —
prompt, transport, parsing, validation, retry, fallback — is exercised.
"""
import json
import sys

import requests

import config
import interpreter
from app import app

ok = True


def check(label, condition, detail=""):
    global ok
    if not condition:
        ok = False
    print(f"[{'PASS' if condition else 'FAIL'}] {label}" + (f"  ({detail})" if detail else ""))


# ---- fake provider -------------------------------------------------------

class FakeResponse:
    def __init__(self, payload=None, status=200, content=None, exc=None):
        self._payload = payload
        self._content = content
        self.status_code = status
        self._exc = exc

    def json(self):
        if self._exc:
            raise self._exc
        content = self._content
        if content is None:
            content = json.dumps(self._payload)
        return {"choices": [{"message": {"content": content}}]}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return self.responses.pop(0)


def use(*responses):
    recorder = Recorder()
    recorder.responses = list(responses)
    interpreter.requests.post = recorder
    return recorder


# ---- enable the LLM path -------------------------------------------------

config.LLM_API_KEY = "test-key-not-real"
config.LLM_MODEL = "test-model"
config.LLM_BASE_URL = "https://example.invalid/v1"
config.LLM_TIMEOUT = 5

GOOD = {"item": "mini-fridge", "category": "appliances", "condition": "working",
        "keywords": ["fridge", "mini"], "quantity": 1}


def reply(payload=None, **kwargs):
    return FakeResponse(payload=payload, **kwargs)


# ---- T3.1 transport ------------------------------------------------------

print("== T3.1 transport ==")
rec = use(reply(GOOD))
intent = interpreter.interpret("working mini fridge")
check("calls base_url + /chat/completions",
      rec.calls[0]["url"] == "https://example.invalid/v1/chat/completions", rec.calls[0]["url"])
check("uses the configured model", rec.calls[0]["json"]["model"] == "test-model")
check("temperature 0", rec.calls[0]["json"]["temperature"] == 0)
check("asks for JSON mode", rec.calls[0]["json"]["response_format"] == {"type": "json_object"})
check("sends system + user messages",
      [m["role"] for m in rec.calls[0]["json"]["messages"]] == ["system", "user"])
check("system prompt names the taxonomy", "books_media" in rec.calls[0]["json"]["messages"][0]["content"])
check("auth header comes from config",
      rec.calls[0]["headers"]["Authorization"] == "Bearer test-key-not-real")
check("timeout from config", rec.calls[0]["timeout"] == 5)
check("source is llm", intent.source == "llm", intent.source)
check("parses category", intent.category == "appliances", intent.category)

print("\n== T3.2 validation ==")
use(reply({**GOOD, "category": "toaster"}))
intent = interpreter.interpret("a toaster")
check("off-taxonomy category -> falls back", intent.source == "keyword", intent.source)

use(reply({"item": "couch", "category": "furniture", "keywords": [], "quantity": 1}))
intent = interpreter.interpret("a couch")
check("missing condition -> unknown, still llm",
      intent.source == "llm" and intent.condition == "unknown",
      f"{intent.source}/{intent.condition}")

use(reply({**GOOD, "condition": "shiny"}))
check("invalid condition -> falls back", interpreter.interpret("a fridge").source == "keyword")

use(reply({"category": "appliances", "condition": "working"}))
check("missing item -> falls back", interpreter.interpret("a fridge").source == "keyword")

use(reply({**GOOD, "quantity": "7"}))
check("string quantity coerced", interpreter.interpret("7 fridges").quantity == 7)

use(reply({**GOOD, "quantity": 999}))
check("quantity clamped", interpreter.interpret("fridges").quantity == 99)

use(reply({**GOOD, "keywords": "fridge"}))
check("non-list keywords tolerated", interpreter.interpret("fridge").source == "llm")

use(reply(content="```json\n" + json.dumps(GOOD) + "\n```"))
check("fenced JSON is unwrapped", interpreter.interpret("fridge").source == "llm")

use(reply(content="not json at all"))
check("garbage content -> falls back", interpreter.interpret("fridge").source == "keyword")

use(reply(GOOD, status=500))
check("HTTP 500 -> falls back", interpreter.interpret("fridge").source == "keyword")

use(FakeResponse(exc=requests.Timeout("too slow")))
check("timeout -> falls back", interpreter.interpret("fridge").source == "keyword")

use(FakeResponse(exc=ValueError("bad body")))
check("bad body -> falls back", interpreter.interpret("fridge").source == "keyword")

print("\n== T3.1b response_format retry ==")
rec = use(reply(status=400), reply(GOOD))
intent = interpreter.interpret("fridge")
check("retried after 400", len(rec.calls) == 2, str(len(rec.calls)))
check("retry dropped response_format", "response_format" not in rec.calls[1]["json"])
check("retry succeeded", intent.source == "llm", intent.source)

print("\n== keyword enrichment ==")
use(reply({"item": "mattress", "category": "mattresses", "condition": "broken",
           "keywords": ["mattress"], "quantity": 1}))
intent = interpreter.interpret("stained king mattress, springs are shot")
check("donor's own words reach the haystack", "stained" in intent.keywords, str(intent.keywords))

# ---- T3.3 disabled mode --------------------------------------------------

print("\n== T3.3 no key ==")
saved = config.LLM_API_KEY
config.LLM_API_KEY = ""
rec = use(reply(GOOD))
intent = interpreter.interpret("working mini fridge")
check("makes no HTTP call", rec.calls == [], str(len(rec.calls)))
check("source is keyword", intent.source == "keyword", intent.source)
check("still interprets", intent.category == "appliances", intent.category)
config.LLM_API_KEY = saved

# ---- T3.4 demo cases, AI on vs off ---------------------------------------

print("\n== T3.4 demo cases: AI vs keyword ==")
CASES = [
    ("Working mini-fridge, clean but scuffed. I need someone to pick it up.", "pickup",
     {"item": "mini-fridge", "category": "appliances", "condition": "working",
      "keywords": ["fridge", "mini"], "quantity": 1}),
    ("Two bags of winter coats and some paperback novels. I can drop them off.", "dropoff",
     {"item": "coat", "category": "clothing", "condition": "unknown",
      "keywords": ["coats", "books"], "quantity": 2}),
    ("Stained king mattress, springs are shot.", "dropoff",
     {"item": "mattress", "category": "mattresses", "condition": "broken",
      "keywords": ["mattress", "stained"], "quantity": 1}),
]

client = app.test_client()

config.LLM_API_KEY = ""
off = [
    client.post("/match", json={"text": text, "logistics": logistics}).get_json()
    for text, logistics, _ in CASES
]

config.LLM_API_KEY = saved
on = []
for text, logistics, model_json in CASES:
    use(reply(model_json))
    on.append(client.post("/match", json={"text": text, "logistics": logistics}).get_json())

for index, (text, _, _) in enumerate(CASES, start=1):
    a, b = off[index - 1], on[index - 1]
    same_cards = [c["org_id"] for c in a["cards"]] == [c["org_id"] for c in b["cards"]]
    same_empty = (a["empty"] is None) == (b["empty"] is None)
    check(f"case {index}: same matches with AI on and off", same_cards,
          f"{[c['org_id'] for c in a['cards']]} vs {[c['org_id'] for c in b['cards']]}")
    check(f"case {index}: same empty-state outcome", same_empty)
    check(f"case {index}: AI run is labelled llm", b["interpreted"]["source"] == "llm",
          b["interpreted"]["source"])
    check(f"case {index}: off run is labelled keyword", a["interpreted"]["source"] == "keyword")

check("case 3 still explains itself under AI",
      any("exclude mattresses" in line for line in on[2]["empty"]["lines"]))

# ---- D8 still holds when the model mislabels -----------------------------

print("\n== D8 hardening through the LLM path ==")
use(reply({"item": "mattress", "category": "furniture", "condition": "unknown",
           "keywords": ["mattress", "stained"], "quantity": 1}))
mis = client.post("/match", json={"text": "stained king mattress", "logistics": "dropoff"}).get_json()
check("model says 'furniture', matcher still refuses a mattress",
      mis["cards"] == [], str([c["org_id"] for c in mis["cards"]]))
check("and says why", any("exclude mattresses" in line for line in mis["empty"]["lines"]))

print()
print("ALL PASS" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
