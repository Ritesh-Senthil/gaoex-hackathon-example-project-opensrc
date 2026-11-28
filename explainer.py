"""S5 · Explainer — turns matches and rejections into words.

Every claim here is assembled from a field on the matched Org record. Nothing
is invented, which is why the copy can be trusted in a demo and why the empty
state can be specific instead of "no results".
"""

from __future__ import annotations

from matcher import Match, Rejection

CATEGORY_LABELS = {
    "furniture": "furniture",
    "appliances": "appliances",
    "clothing": "clothing",
    "books_media": "books and media",
    "electronics": "electronics",
    "housewares": "housewares",
    "bedding": "bedding",
    "food": "food",
    "pet_supplies": "pet supplies",
    "baby_gear": "baby gear",
    "mattresses": "mattresses",
    "unknown": "that kind of item",
}


def label(category: str) -> str:
    return CATEGORY_LABELS.get(category, category.replace("_", " "))


def _sentence(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    return text if text.endswith((".", "!", "?")) else text + "."


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def _join(names: list[str]) -> str:
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _short_quote(text: str, limit: int = 64) -> str:
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "…"
    # Strip trailing punctuation so the title doesn't end in `.”.`
    return text.rstrip(" .!?")


def _card(match: Match, category: str, logistics: str, position: int, total: int) -> dict:
    org = match.org

    # "Why it fits" — the org's own acceptance rules. Never logistics.
    why: list[str] = []
    if category == "unknown":
        why.append("Accepts this kind of donation.")
    else:
        why.append(f"Accepts {label(category)}.")

    if org.requires_working and org.condition_note:
        why.append(f"Must be {_lower_first(_sentence(org.condition_note))}")
    elif org.condition_note:
        why.append(f"Condition: {_sentence(org.condition_note)}")

    # "How to donate" — when, where, and what to do on arrival.
    how: list[str] = []
    if logistics == "pickup" and org.pickup_note:
        how.append(f"Pickup: {_lower_first(_sentence(org.pickup_note))}")
    elif logistics == "dropoff" and org.dropoff_note:
        how.append(f"Drop-off: {_lower_first(_sentence(org.dropoff_note))}")
    if org.process:
        how.append(_sentence(org.process))

    if total > 1:
        badge = "Best match" if position == 0 else "Also accepts this"
    else:
        badge = None

    return {
        "org_id": org.org_id,
        "name": org.name,
        "badge": badge,
        "why": why,
        "how": how,
        "address": org.address,
        "contact": org.contact,
        "score": match.score,
    }


def _empty_state(
    rejections: list[Rejection], category: str, logistics: str, text: str
) -> dict:
    lines: list[str] = []

    def names_for(reason: str) -> list[str]:
        return [r.org.name for r in rejections if r.reason == reason]

    excluded = [r for r in rejections if r.reason == "excluded"]
    if excluded:
        tokens = " or ".join(dict.fromkeys(r.detail for r in excluded))
        names = [r.org.name for r in excluded]
        if len(excluded) == len(rejections):
            # Everyone excludes it — naming six orgs is noise, say it plainly.
            lines.append(f"None of our organizations accept {tokens}.")
        else:
            verb = "exclude" if len(names) > 1 else "excludes"
            lines.append(f"{_join(names)} {verb} {tokens}.")

    needs_working = names_for("needs_working")
    if needs_working:
        verb = "need" if len(needs_working) > 1 else "needs"
        lines.append(f"{_join(needs_working)} {verb} items in working order.")

    # Only worth mentioning logistics for orgs that would otherwise accept it.
    logistics_names = [
        r.org.name
        for r in rejections
        if r.reason == "logistics" and category in r.org.accepts
    ]
    if logistics_names:
        verb = "accept" if len(logistics_names) > 1 else "accepts"
        be = "are" if len(logistics_names) > 1 else "is"
        limitation = (
            "drop-off only" if logistics == "pickup" else "not set up for drop-off"
        )
        lines.append(f"{_join(logistics_names)} {verb} this item but {be} {limitation}.")

    # Only say "nothing takes it" when that is literally true.
    anyone_accepts = any(category in r.org.accepts for r in rejections)
    if not anyone_accepts and category != "unknown":
        lines.append(f"Nothing on our list takes {label(category)}.")

    if category == "unknown" and not lines:
        lines.insert(
            0,
            "We couldn't tell what kind of item that is. Try naming it plainly — "
            "for example “couch”, “coats” or “books”.",
        )

    # Never return a title with nothing under it.
    if not lines:
        lines.append("Nothing on our list matches that.")

    return {
        "title": f"No match for “{_short_quote(text)}”.",
        "lines": lines[:3],
    }


def explain(
    matches: list[Match],
    rejections: list[Rejection],
    category: str,
    logistics: str,
    text: str,
) -> dict:
    """API payload: cards, or an empty state that explains itself."""
    if matches:
        return {
            "cards": [
                _card(match, category, logistics, index, len(matches))
                for index, match in enumerate(matches)
            ],
            "empty": None,
        }
    return {
        "cards": [],
        "empty": _empty_state(rejections, category, logistics, text),
    }
