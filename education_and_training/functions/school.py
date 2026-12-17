"""The school's visit calendar: campus tours and open days.

These are values the tools enforce, so they stay in code, not in variant attributes. They stand
in for the school's calendar or admissions system until it is connected: replace them, or read
them from that system, before go-live.
"""

from _gen import *  # <AUTO GENERATED>

# TEMPLATE: campus tours run on these weekdays at these times, inside the opening hours.
TOUR_WEEKDAYS = (1, 2, 3)  # Tuesday, Wednesday, Thursday
TOUR_TIMES = ("10:00", "14:00")
TOUR_MINUTES = 45
# TEMPLATE: open days run on these weekdays at this time, whatever the office hours.
OPEN_DAY_WEEKDAYS = (5,)  # Saturday
OPEN_DAY_TIMES = ("10:00",)
OPEN_DAY_MINUTES = 120
VISIT_MAX_DAYS_AHEAD = 28  # visits from tomorrow to four weeks ahead

VISITS = {"tour": "a campus tour", "open_day": "a place at the open day"}


@func_description("[UTIL] Visit calendar rules, not callable directly")
def school(conv: Conversation):
    return "Visit calendar rules module."


def visit_type(value) -> str:
    """'tour' or 'open_day' as the model passed it (any case); "" for anything else."""
    text = str(value or "").strip().lower()
    return text if text in VISITS else ""
