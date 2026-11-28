"""S3 · Catalog — owns orgs.csv.

Read-only. Parses the CSV once, validates it, and hands back Org records.
Bad data fails at boot with a message that names the row and column, rather
than producing a mysterious empty result three screens later.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from taxonomy import CATEGORIES

CSV_PATH = Path(__file__).parent / "orgs.csv"

REQUIRED_COLUMNS = (
    "org_id",
    "name",
    "accepts",
    "excludes",
    "requires_working",
    "condition_note",
    "pickup",
    "dropoff",
    "pickup_note",
    "dropoff_note",
    "address",
    "contact",
    "process",
)

_TRUE = {"yes", "true", "y", "1"}
_FALSE = {"no", "false", "n", "0"}


@dataclass(frozen=True)
class Org:
    org_id: str
    name: str
    accepts: tuple[str, ...]
    excludes: tuple[str, ...]
    requires_working: bool
    condition_note: str
    pickup: bool
    dropoff: bool
    pickup_note: str
    dropoff_note: str
    address: str
    contact: str
    process: str


def _split_list(value: str) -> tuple[str, ...]:
    """'a;b; c' -> ('a', 'b', 'c'). Empty cells become an empty tuple."""
    return tuple(part.strip() for part in value.split(";") if part.strip())


def _parse_bool(value: str, row: int, column: str) -> bool:
    normalised = value.strip().lower()
    if normalised in _TRUE:
        return True
    if normalised in _FALSE:
        return False
    raise ValueError(
        f"orgs.csv row {row}, column '{column}': expected yes/no, got {value!r}"
    )


def load(path: Path | str = CSV_PATH) -> list[Org]:
    """Parse and validate the catalog. Raises ValueError on bad data."""
    path = Path(path)
    if not path.exists():
        raise ValueError(f"catalog not found: {path}")

    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing = [column for column in REQUIRED_COLUMNS if column not in header]
        if missing:
            raise ValueError(
                f"orgs.csv is missing column(s): {', '.join(missing)}"
            )

        orgs: list[Org] = []
        seen: set[str] = set()

        for row_number, row in enumerate(reader, start=2):
            org_id = row["org_id"].strip()
            if not org_id:
                raise ValueError(f"orgs.csv row {row_number}: empty 'org_id'")
            if org_id in seen:
                raise ValueError(
                    f"orgs.csv row {row_number}: duplicate org_id {org_id!r}"
                )
            seen.add(org_id)

            accepts = _split_list(row["accepts"])
            unknown = [category for category in accepts if category not in CATEGORIES]
            if unknown:
                raise ValueError(
                    f"orgs.csv row {row_number}, column 'accepts': "
                    f"unknown categor{'y' if len(unknown) == 1 else 'ies'} "
                    f"{', '.join(repr(u) for u in unknown)} — "
                    f"allowed: {', '.join(CATEGORIES)}"
                )

            orgs.append(
                Org(
                    org_id=org_id,
                    name=row["name"].strip(),
                    accepts=accepts,
                    excludes=_split_list(row["excludes"]),
                    requires_working=_parse_bool(
                        row["requires_working"], row_number, "requires_working"
                    ),
                    condition_note=row["condition_note"].strip(),
                    pickup=_parse_bool(row["pickup"], row_number, "pickup"),
                    dropoff=_parse_bool(row["dropoff"], row_number, "dropoff"),
                    pickup_note=row["pickup_note"].strip(),
                    dropoff_note=row["dropoff_note"].strip(),
                    address=row["address"].strip(),
                    contact=row["contact"].strip(),
                    process=row["process"].strip(),
                )
            )

    if not orgs:
        raise ValueError("orgs.csv contains a header but no organization rows")

    return orgs


_cache: list[Org] | None = None


def all() -> list[Org]:  # noqa: A001 - mirrors the interface in DESIGN.md
    """Load once, reuse. The matcher treats the result as read-only."""
    global _cache
    if _cache is None:
        _cache = load()
    return _cache
