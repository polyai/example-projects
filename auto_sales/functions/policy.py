"""The dealership's business rules, from the `policy_*` variant attributes.

Template defaults, confirmed with the business at onboarding (the scrape never writes policy_*).
Code reads them here and nowhere else; a value it can't read logs a warning and uses the
template default. Blank means "no such rule", as each function says.
"""

import re

from _gen import *  # <AUTO GENERATED>

DEFAULT_BOOKING_HORIZON_DAYS = 7
BLANKS = ("", "na", "n/a", "none", "-", "null", "unknown")


@func_description("[UTIL] Dealership policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Dealership policy module."


def text(conv, name: str) -> str:
    """The attribute as written, '' when blank."""
    value = str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""
    return "" if value.lower() in BLANKS else value


def _number(conv, name: str) -> int | None:
    value = text(conv, name)
    if not value:
        return None
    found = re.search(r"\d[\d,]*", value)
    if not found:
        conv.log.warning("Unreadable policy value", attribute=name, value=value)
        return None
    return int(found.group(0).replace(",", ""))


def deposit_amount(conv) -> int:
    """The deposit that holds a car, in dollars. 0 (blank or $0): no deposit is set, so a hold
    request becomes a message for the sales team."""
    return _number(conv, "policy_deposit_amount") or 0


def say_deposit(conv) -> str:
    """'$500' for the spoken lines."""
    return f"${deposit_amount(conv):,}"


def hold_hours(conv) -> int:
    """How long a paid deposit holds the car. 0 (blank): the length isn't said."""
    return _number(conv, "policy_hold_hours") or 0


def booking_horizon_days(conv) -> int:
    """How many days ahead test drives and appraisals can be booked. Blank: 7."""
    days = _number(conv, "policy_booking_horizon_days")
    return days if days and days > 0 else DEFAULT_BOOKING_HORIZON_DAYS


def test_drive_bring(conv) -> str:
    """What a test driver brings ('a valid driver's license'). Blank: nothing is said."""
    return text(conv, "policy_test_drive_bring")


def appraisal_bring(conv) -> str:
    """What to bring to a trade-in appraisal. Blank: nothing is said."""
    return text(conv, "policy_appraisal_bring")


def hold_sentence(conv) -> str:
    """The deposit rule in one sentence, or '' when no deposit is set."""
    if not deposit_amount(conv):
        return ""
    held = f"held for {hold_hours(conv)} hours" if hold_hours(conv) else "held"
    return (
        f"A car is {held} once a {say_deposit(conv)} deposit is paid through a secure "
        "link. Card details are never taken over the phone, and the car isn't held until the "
        "deposit is paid."
    )
