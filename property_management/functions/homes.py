"""Homes to let and the tour calendar's mechanics.

Floor plan sizes are the generic ones a caller names (studio to three-bedroom). How many are
free, and the rent range, come from the property management system (api_client); the mock
gives counts but no rents, so rents come only from the community's website. How far ahead a
home can be held and tours booked are policy_* attributes (functions/policy.py).
"""

from _gen import *  # <AUTO GENERATED>

FLOOR_PLANS = {
    "studio": {"label": "studio"},
    "one_bedroom": {"label": "one-bedroom"},
    "two_bedroom": {"label": "two-bedroom"},
    "three_bedroom": {"label": "three-bedroom"},
}
ALIASES = {
    "studio": "studio", "efficiency": "studio", "0": "studio",
    "one": "one_bedroom", "1": "one_bedroom", "one_bed": "one_bedroom", "1_bedroom": "one_bedroom",
    "two": "two_bedroom", "2": "two_bedroom", "two_bed": "two_bedroom", "2_bedroom": "two_bedroom",
    "three": "three_bedroom", "3": "three_bedroom", "three_bed": "three_bedroom",
    "3_bedroom": "three_bedroom",
}  # fmt: skip
# The mock tour calendar's mechanics (a connected calendar gives its own free times).
TOUR_STEP_MINUTES = 30  # tours start on the hour and the half hour
TOUR_LEAD_MINUTES = 60  # the earliest tour is an hour from now
TOUR_LAST_START_BEFORE_CLOSE = (
    60  # the last tour starts an hour before the office closes
)


@func_description("[UTIL] Community rules, not callable directly")
def homes(conv: Conversation):
    return "Community rules module."


def plan_key(value) -> str:
    """A FLOOR_PLANS key exactly as passed (any case); '' for anything else."""
    text = str(value or "").strip().lower()
    return text if text in FLOOR_PLANS else ""


def label(key: str) -> str:
    return FLOOR_PLANS.get(key, {}).get("label", "")


def money(n: int) -> str:
    return f"${int(n):,}"
