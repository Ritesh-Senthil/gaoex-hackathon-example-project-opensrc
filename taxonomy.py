"""The fixed vocabulary. Single source of truth — import from here, never retype.

Two vocabularies, deliberately different:

CATEGORIES  — the donor-facing taxonomy. The interpreter must map every item
              into one of these, or answer "unknown". `accepts` in orgs.csv is
              validated against this list, so a typo in the CSV fails loudly.

CONDITIONS  — what the interpreter is allowed to say about an item's state.

`excludes` in orgs.csv is intentionally NOT constrained to CATEGORIES. It is a
free-form token list, because it is matched against the item text and keywords
too (see DESIGN.md D8) — e.g. "car_seats" and "hazardous" are useful rejection
tokens that no donor would ever type as a category.
"""

CATEGORIES = (
    "furniture",
    "appliances",
    "clothing",
    "books_media",
    "electronics",
    "housewares",
    "bedding",
    "food",
    "pet_supplies",
    "baby_gear",
    "mattresses",
)

CONDITIONS = ("working", "broken", "unknown")
