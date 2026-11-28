"""S2 · Interpreter — free text to a structured Intent.

Phase 2 state: keyword matching only. Phase 3 puts an LLM call in front of
this, and `keyword_interpret` becomes the fallback that runs when the model is
missing, slow, or wrong. Everything downstream is unchanged either way.

The Intent is the only thing the matcher ever sees, so both paths must produce
the same five fields with values from the fixed vocabulary in taxonomy.py.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

import requests

import config
from taxonomy import CATEGORIES, CONDITIONS


@dataclass
class Intent:
    item: str
    category: str
    condition: str
    keywords: list[str] = field(default_factory=list)
    quantity: int = 1
    source: str = "keyword"  # "llm" or "keyword" — shown in the UI, never guessed


# Longest phrases first so "pet food" wins over "food" and "car seat" over "seat".
SYNONYMS: dict[str, str] = {
    # appliances
    "refrigerator": "appliances",
    "fridge": "appliances",
    "freezer": "appliances",
    "microwave": "appliances",
    "washer": "appliances",
    "dryer": "appliances",
    "dishwasher": "appliances",
    "stove": "appliances",
    "oven": "appliances",
    "toaster": "appliances",
    "blender": "appliances",
    # furniture
    "bookshelf": "furniture",
    "dresser": "furniture",
    "bed frame": "furniture",
    "couch": "furniture",
    "sofa": "furniture",
    "chair": "furniture",
    "table": "furniture",
    "desk": "furniture",
    # mattresses
    "box spring": "mattresses",
    "mattress": "mattresses",
    # clothing
    "sweater": "clothing",
    "jacket": "clothing",
    "shirt": "clothing",
    "pants": "clothing",
    "dress": "clothing",
    "shoes": "clothing",
    "coat": "clothing",
    "clothes": "clothing",
    # books & media
    "textbook": "books_media",
    "novel": "books_media",
    "book": "books_media",
    "dvd": "books_media",
    "record": "books_media",
    "cd": "books_media",
    # electronics
    "laptop": "electronics",
    "computer": "electronics",
    "television": "electronics",
    "monitor": "electronics",
    "printer": "electronics",
    "phone": "electronics",
    "cable": "electronics",
    "tv": "electronics",
    # housewares
    "kitchenware": "housewares",
    "plate": "housewares",
    "dish": "housewares",
    "pot": "housewares",
    "pan": "housewares",
    "lamp": "housewares",
    # bedding
    "blanket": "bedding",
    "pillow": "bedding",
    "sheet": "bedding",
    "towel": "bedding",
    # food
    "canned": "food",
    "cereal": "food",
    "pasta": "food",
    "rice": "food",
    "food": "food",
    # pet supplies
    "pet food": "pet_supplies",
    "leash": "pet_supplies",
    "litter": "pet_supplies",
    "crate": "pet_supplies",
    # baby gear
    "stroller": "baby_gear",
    "crib": "baby_gear",
    "diaper": "baby_gear",
    "car seat": "baby_gear",
}

# Broken is checked before working, so "stopped working" is not read as "working".
_BROKEN_PHRASES = (
    "not working",
    "doesn't work",
    "does not work",
    "stopped working",
    "no longer works",
    "won't turn on",
    "wont turn on",
    "missing parts",
    "broken",
    "cracked",
    "damaged",
    "faulty",
    "leaking",
    "leaks",
    "ripped",
    "torn",
    "shot",
    "dead",
)

_WORKING_PHRASES = (
    "still works",
    "brand new",
    "new in box",
    "like new",
    "gently used",
    "working",
    "works",
    "runs",
    "functional",
)

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "could",
    "do", "for", "from", "get", "got", "have", "i", "if", "in", "is", "it",
    "its", "just", "my", "need", "needs", "of", "on", "or", "our", "out",
    "some", "that", "the", "them", "they", "this", "to", "two", "up", "want",
    "we", "with", "you", "your", "someone", "old", "bit", "very",
}

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "dozen": 12,
}


def _normalise(text: str) -> str:
    """Lowercase, punctuation to spaces, collapse whitespace."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text.lower())).strip()


def _find_phrase(phrase: str, haystack: str) -> int:
    """Index of a whole-word match, or -1. Tolerates a plural suffix."""
    pattern = r"\b" + re.escape(phrase) + r"(?:e?s)?\b"
    match = re.search(pattern, haystack)
    return match.start() if match else -1


def _detect_condition(haystack: str) -> str:
    if any(_find_phrase(p, haystack) >= 0 for p in _BROKEN_PHRASES):
        return "broken"
    if any(_find_phrase(p, haystack) >= 0 for p in _WORKING_PHRASES):
        return "working"
    return "unknown"


def _detect_quantity(text: str, tokens: list[str]) -> int:
    for token in tokens:
        if token.isdigit():
            value = int(token)
            if 1 <= value <= 99:
                return value
    for token in tokens:
        if token in _NUMBER_WORDS:
            return _NUMBER_WORDS[token]
    return 1


def keyword_interpret(text: str) -> Intent:
    """The fallback path. Must never raise and must always return a full Intent."""
    haystack = _normalise(text)
    tokens = haystack.split()

    matches: list[tuple[int, int, str, str]] = []
    for phrase, category in SYNONYMS.items():
        position = _find_phrase(phrase, haystack)
        if position >= 0:
            matches.append((position, -len(phrase), phrase, category))
    matches.sort()

    if matches:
        _, _, phrase, category = matches[0]
        item = phrase
    else:
        category = "unknown"
        words = [t for t in tokens if t not in _STOPWORDS]
        item = " ".join(words[:5]) or text.strip()[:40] or "item"

    condition = _detect_condition(haystack)
    if condition not in CONDITIONS:  # defensive; _detect_condition is total
        condition = "unknown"
    if category not in CATEGORIES and category != "unknown":  # defensive
        category = "unknown"

    keywords = list(dict.fromkeys(t for t in tokens if len(t) > 2 and t not in _STOPWORDS))

    return Intent(
        item=item,
        category=category,
        condition=condition,
        keywords=keywords,
        quantity=_detect_quantity(text, tokens),
    )


# ---------------------------------------------------------------------------
# LLM path (S6 transport + S2 interpretation)
# ---------------------------------------------------------------------------

log = logging.getLogger(__name__)

_ALLOWED_CATEGORIES = set(CATEGORIES) | {"unknown"}

SYSTEM_PROMPT = """You convert a donation description into JSON. Reply with JSON only.

Allowed categories: furniture, appliances, clothing, books_media, electronics, housewares, bedding, food, pet_supplies, baby_gear, mattresses. If none fits, use "unknown".
Allowed conditions: "working", "broken", "unknown".

Rules:
- Return exactly one JSON object, never a list or an array. If several items are mentioned, describe only the first one.
- "working" means usable as-is, even if scuffed or old. "broken" means it does not function.
- If the condition is not stated, use "unknown". Never guess.
- keywords: 3-8 lowercase words taken from the description, singular where natural.
- quantity: integer, default 1.
- item: a short noun label, 1-4 words, lowercase.
- Never invent a category outside the list. Never name an organization.

Input: "old couch, has a rip in the arm, can't deliver it"
Output: {"item":"couch","category":"furniture","condition":"broken","keywords":["couch","rip","sofa"],"quantity":1}

Input: "3 boxes of kids books, nothing wrong with them"
Output: {"item":"books","category":"books_media","condition":"unknown","keywords":["books","kids","boxes"],"quantity":3}

Input: "two bags of winter coats and some paperback novels"
Output: {"item":"coat","category":"clothing","condition":"unknown","keywords":["coat","winter","bag"],"quantity":2}"""


def _strip_fences(raw: str) -> str:
    """Models sometimes wrap JSON in ``` fences even in JSON mode."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _validate(payload: object, text: str) -> Intent:
    """Turn the model's JSON into an Intent, or raise. Reject, don't repair."""
    if not isinstance(payload, dict):
        raise ValueError("model returned a non-object")

    item = payload.get("item")
    if not isinstance(item, str) or not item.strip():
        raise ValueError("model returned no item")

    category = payload.get("category")
    if category not in _ALLOWED_CATEGORIES:
        raise ValueError(f"model returned off-taxonomy category {category!r}")

    condition = payload.get("condition", "unknown")
    if condition not in CONDITIONS:
        raise ValueError(f"model returned unknown condition {condition!r}")

    raw_keywords = payload.get("keywords", [])
    if not isinstance(raw_keywords, list):
        raw_keywords = []
    keywords = [str(word).strip().lower() for word in raw_keywords if str(word).strip()]

    try:
        quantity = int(payload.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1
    quantity = max(1, min(99, quantity))

    # Enrichment, not repair: guarantee the exclusion haystack contains the
    # donor's own words even if the model omits keywords. It never overrides
    # the model's category or condition.
    fallback = keyword_interpret(text)
    keywords = list(dict.fromkeys([*keywords, *fallback.keywords]))[:16]

    return Intent(
        item=item.strip()[:80],
        category=category,
        condition=condition,
        keywords=keywords,
        quantity=quantity,
        source="llm",
    )


def _request_completion(text: str) -> requests.Response:
    url = f"{config.LLM_BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.LLM_MODEL,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "response_format": {"type": "json_object"},
    }

    response = requests.post(url, headers=headers, json=payload, timeout=config.LLM_TIMEOUT)

    # Some OpenAI-compatible providers reject response_format outright. Retry
    # once without it rather than losing the AI path to a compatibility quirk.
    if response.status_code == 400 and "response_format" in payload:
        log.info("provider rejected response_format; retrying without it")
        payload.pop("response_format")
        response = requests.post(
            url, headers=headers, json=payload, timeout=config.LLM_TIMEOUT
        )

    response.raise_for_status()
    return response


def llm_interpret(text: str) -> Intent:
    """One attempt at the model. Raises on any problem — callers fall back."""
    response = _request_completion(text)
    content = response.json()["choices"][0]["message"]["content"]
    return _validate(json.loads(_strip_fences(content)), text)


def interpret(text: str) -> Intent:
    """Public entry point: try the model, fall back to keywords on any failure.

    Never raises. The `source` field records which path actually ran, so the UI
    can show it honestly instead of claiming AI when the fallback fired.
    """
    if not config.llm_enabled():
        intent = keyword_interpret(text)
        log.info("interpret: keyword (llm disabled) -> %s/%s", intent.category, intent.condition)
        return intent

    try:
        intent = llm_interpret(text)
        log.info("interpret: llm -> %s/%s", intent.category, intent.condition)
        return intent
    except Exception as exc:  # noqa: BLE001 - any failure must degrade, not crash
        # Log the type only; never the message, which could echo request data.
        log.warning("interpret: llm failed (%s), using keywords", type(exc).__name__)
        intent = keyword_interpret(text)
        log.info("interpret: keyword -> %s/%s", intent.category, intent.condition)
        return intent
