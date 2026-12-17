"""The center's operational rules: rooms by age, weekly fees, the youngest start, and tours.

These are values the tools enforce or quote, so they stay in code, not in variant attributes:
a wrong scraped value here would change what the agent does. Callers hear them through the
tools. They stand in for the center's childcare management system (Brightwheel, Procare and
the like) until it is connected: replace them, or read them from that system, before go-live.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>

# TEMPLATE: the rooms, youngest first. A child goes in the room for their age in whole months
# on the first day of the start month: up to (not including) `below_months`. Weekly fees in
# dollars; part_time None means the room is full time only.
ROOMS = {
    "infants": {
        "label": "Infants",
        "below_months": 15,
        "full_time": 420,
        "part_time": None,
    },
    "toddlers": {
        "label": "Toddlers",
        "below_months": 36,
        "full_time": 380,
        "part_time": 260,
    },
    "preschool": {
        "label": "Preschool",
        "below_months": 48,
        "full_time": 320,
        "part_time": 220,
    },
    "pre_k": {"label": "Pre-K", "below_months": 60, "full_time": 300, "part_time": 210},
}
MIN_AGE_DAYS = 42  # a child must be six weeks old on the first day
PART_TIME_DAYS = "Monday, Wednesday and Friday"
MAX_START_MONTHS_AHEAD = 24  # how far ahead a start month can be checked
SCHEDULES = {"full_time": "full-time", "part_time": "part-time"}
TOUR_WEEKDAYS = (1, 2, 3)  # Tuesday, Wednesday, Thursday
TOUR_TIMES = ("09:30", "15:30")
TOUR_MINUTES = 30
TOUR_MAX_DAYS_AHEAD = 21  # tours from tomorrow to three weeks ahead

_MONTHS = [
    "January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December",
]  # fmt: skip


@func_description("[UTIL] Center rules, not callable directly")
def center(conv: Conversation):
    return "Center rules module."


def label(room: str) -> str:
    return ROOMS.get(room, {}).get("label", "")


def schedule(value) -> str:
    """'full_time' or 'part_time' as the model passed it (any case); "" for anything else."""
    text = str(value or "").strip().lower()
    return text if text in SCHEDULES else ""


def room_named(value) -> str:
    """A room key from ROOMS as the model passed it (any case); "" for anything else."""
    text = str(value or "").strip().lower()
    return text if text in ROOMS else ""


def month(value) -> date | None:
    """The first of the month for the model's 'YYYY-MM' (or a stored 'YYYY-MM-DD'); None if
    it isn't one."""
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", text):
        return None
    try:
        return date(int(text[:4]), int(text[5:7]), 1)
    except ValueError:
        return None


def say_month(d: date) -> str:
    return f"{_MONTHS[d.month - 1]} {d.year}"


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def months_old(birth: date, on: date) -> int:
    months = (on.year - birth.year) * 12 + (on.month - birth.month)
    return months - 1 if on.day < birth.day else months


def room_for(birth: date, start: date) -> tuple[str, str]:
    """(room, "") for the child's age on the first of the start month, or ("", reason):
    too_young (under six weeks) or too_old (five or over)."""
    if (start - birth).days < MIN_AGE_DAYS:
        return "", "too_young"
    age = months_old(birth, start)
    for room, info in ROOMS.items():
        if age < info["below_months"]:
            return room, ""
    return "", "too_old"


def earliest_start(birth: date) -> date:
    ready = birth + timedelta(days=MIN_AGE_DAYS)
    first = date(ready.year, ready.month, 1)
    return first if first == ready else add_months(first, 1)


def fee(room: str, sched: str) -> int | None:
    return ROOMS[room][sched] if room in ROOMS and sched in SCHEDULES else None


def money(n: int) -> str:
    return f"${n:,} a week"
