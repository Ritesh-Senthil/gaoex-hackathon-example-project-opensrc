"""S4 · Matcher — pure functions, no I/O, no AI.

Hard filters decide eligibility; scoring only orders whoever survives. Every
rejection carries a reason, because the empty state is built from them.
"""

from __future__ import annotations

from dataclasses import dataclass

from catalog import Org
from interpreter import Intent

# Ordered by how actionable the reason is to a donor.
REASONS = ("logistics", "excluded", "not_accepted", "needs_working")


@dataclass(frozen=True)
class Rejection:
    org: Org
    reason: str
    detail: str


@dataclass(frozen=True)
class Match:
    org: Org
    score: int


def _haystack(intent: Intent) -> str:
    """Item + keywords, lowercased, underscores as spaces.

    This is what exclusion tokens are checked against, so a misclassified
    mattress still trips an org's "mattresses" exclusion (DESIGN.md D8).
    """
    return " ".join([intent.item, *intent.keywords]).lower().replace("_", " ")


def _token_hit(token: str, haystack: str) -> bool:
    """Whole-word-ish containment that tolerates plurals both ways."""
    needle = token.lower().replace("_", " ").strip()
    if not needle:
        return False
    if needle in haystack:
        return True
    if needle.endswith("es") and len(needle) > 4 and needle[:-2] in haystack:
        return True
    if needle.endswith("s") and len(needle) > 3 and needle[:-1] in haystack:
        return True
    return False


def _exclusion_hit(org: Org, intent: Intent, haystack: str) -> str | None:
    """The token that rules this org out, or None."""
    if intent.category in org.excludes:
        return intent.category
    for token in org.excludes:
        if _token_hit(token, haystack):
            return token
    return None


def _accepts(org: Org, intent: Intent, haystack: str) -> bool:
    if intent.category != "unknown":
        return intent.category in org.accepts
    # Unknown category: fall back to whether any accepted category appears in
    # the donor's own words, rather than rejecting everything.
    return any(_token_hit(category, haystack) for category in org.accepts)


def _filter(orgs: list[Org], intent: Intent, logistics: str) -> tuple[list[Org], list[Rejection]]:
    haystack = _haystack(intent)
    survivors: list[Org] = []
    rejections: list[Rejection] = []

    for org in orgs:
        if logistics == "pickup" and not org.pickup:
            rejections.append(Rejection(org, "logistics", "no pickup"))
            continue
        if logistics == "dropoff" and not org.dropoff:
            rejections.append(Rejection(org, "logistics", "no drop-off"))
            continue

        excluded_by = _exclusion_hit(org, intent, haystack)
        if excluded_by:
            rejections.append(Rejection(org, "excluded", excluded_by))
            continue

        if not _accepts(org, intent, haystack):
            rejections.append(Rejection(org, "not_accepted", intent.category))
            continue

        if org.requires_working and intent.condition == "broken":
            rejections.append(Rejection(org, "needs_working", org.condition_note))
            continue

        survivors.append(org)

    return survivors, rejections


def _score(org: Org, intent: Intent) -> int:
    """Deliberately small: category acceptance, plus a nudge for a known condition.

    An earlier "+2 keyword overlap" rule was removed — with a fixed taxonomy it
    could never fire (it looked for "books_media" in donor prose). Ranking only
    uses signals we can actually compute from the record.
    """
    score = 0
    if intent.category in org.accepts:
        score += 3
    if intent.condition != "unknown" and not (
        org.requires_working and intent.condition == "broken"
    ):
        score += 1
    return score


def _rank(orgs: list[Org], intent: Intent) -> list[Match]:
    ranked = [Match(org, _score(org, intent)) for org in orgs]
    # Deterministic: best score, then the more specialised org (fewer accepted
    # categories), then org_id. Repeated runs are byte-identical.
    ranked.sort(key=lambda match: (-match.score, len(match.org.accepts), match.org.org_id))
    return ranked[:2]


def match(orgs: list[Org], intent: Intent, logistics: str) -> tuple[list[Match], list[Rejection]]:
    """Eligible orgs (max 2, ranked) plus why everyone else was rejected."""
    survivors, rejections = _filter(orgs, intent, logistics)
    return _rank(survivors, intent), rejections
