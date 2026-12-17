"""The venue's spaces and the event types: what the date check and the hold use.

Spaces come from the scrape-ready `event_spaces` attribute, one per line, "Name: up to N
guests" (any text with a number). Blank means the spaces aren't known: the date is checked for
the venue as a whole and any guest count is taken (lenient until go-live). Set, a party goes in
the smallest space that holds it and a party larger than the biggest space goes to a message.
Prices are never in code: rates come from the venue's website knowledge or the events team.
The booking window and hold length are policies (functions/policy.py); tour times come from the
tour calendar (functions/api_client.py).
"""

import re
from datetime import date

from _gen import *  # <AUTO GENERATED>

WHOLE_VENUE = "venue"  # the space key when no spaces are configured
EVENT_TYPES = ("wedding", "corporate", "party", "fundraiser", "other")
TOUR_MINUTES = 45  # how long a tour blocks on the tour calendar (never spoken)
TOUR_MAX_DAYS_AHEAD = 14  # tours from tomorrow to two weeks ahead


@func_description("[UTIL] Venue spaces, not callable directly")
def venue(conv: Conversation):
    return "Venue spaces module."


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or WHOLE_VENUE


def spaces(conv) -> dict:
    """{key: {"label", "capacity"}} from `event_spaces`; {} when blank or unreadable."""
    variant = conv.variant
    raw = str(getattr(variant, "event_spaces", "") or "") if variant else ""
    found = {}
    for line in re.split(r"[\n;]+", raw):
        if ":" in line:
            name, rest = line.split(":", 1)
        else:
            name, rest = re.split(r"\d", line, maxsplit=1)[0], line
        numbers = re.findall(r"\d[\d,]*", rest)
        name = name.strip(" -,")
        if not name or not numbers:
            continue
        found[_key(name)] = {
            "label": name,
            "capacity": int(numbers[-1].replace(",", "")),
        }
    if raw.strip() and not found:
        conv.log.warning("Unreadable event_spaces", value=raw)
    return found


def largest(conv) -> str:
    known = spaces(conv)
    return max(known, key=lambda s: known[s]["capacity"]) if known else WHOLE_VENUE


def capacity(conv, space: str) -> int:
    """The space's capacity; 0 when spaces aren't known (no limit)."""
    return spaces(conv).get(space, {}).get("capacity", 0)


def space_for(conv, guests: int) -> str:
    """The smallest space that holds the party; the whole venue when spaces aren't known."""
    known = spaces(conv)
    for space in sorted(known, key=lambda s: known[s]["capacity"]):
        if guests <= known[space]["capacity"]:
            return space
    return largest(conv)


def label(conv, space: str) -> str:
    """'the Garden Room', or 'the venue' when spaces aren't known."""
    known = spaces(conv)
    return f"the {known[space]['label']}" if space in known else "the venue"


def guests(value) -> int:
    """The guest count the model passed as digits ('140'); 0 for anything else."""
    text = str(value or "").strip()
    return int(text) if text.isdigit() and int(text) > 0 else 0


def add_months(day, months: int) -> date:
    y = day.year + (day.month - 1 + months) // 12
    m = (day.month - 1 + months) % 12 + 1
    d = day.day
    while True:
        try:
            return date(y, m, d)
        except ValueError:
            d -= 1
