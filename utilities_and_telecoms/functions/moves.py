"""Moving home: the move on this call, its rules and its readback.

request_move (flows/moving_home/functions/) and the verify_caller resume read it through here.
A move needs strict ID&V: it changes the account. The move-out date may be up to MAX_DAYS_BACK ago
(callers often ring after they've gone) and up to `policy_move_horizon_days` ahead.
"""

from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import billing, dates, policy

KEY = "move"
QUESTION = "Shall I put that through?"
MAX_DAYS_BACK = 30
ASK = "When are you moving out, and what's the new address?"


@func_description("[UTIL] The home move on this call, not callable directly")
def moves(conv: Conversation):
    return "Home move helpers module."


def entry_instruction(conv, opener: str = "") -> str:
    """The first thing said in the moving flow, once the caller is verified."""
    said = f"{opener} {ASK}".strip()
    return (
        "If they've already said the move-out date or the new address, call request_move with "
        f'them now, before you reply. Otherwise say: "{said}"'
    )


def past_guide(day: date, days: int = 7) -> str:
    """The days just gone, so the model can turn 'yesterday' or 'last Friday' into
    YYYY-MM-DD (people often ring after they've moved out)."""
    back = [day - timedelta(days=n) for n in range(1, days + 1)]
    listing = ", ".join(
        f"{d.strftime('%A %B')} {d.day} = {d.isoformat()}" for d in back
    )
    return f"Last {days} days: {listing}."


def date_problem(conv, move_out_date: str) -> tuple[str, str]:
    """(YYYY-MM-DD, '') for an allowed move-out date, or ('', instruction). The model passes
    YYYY-MM-DD; code checks it is a real date, no more than MAX_DAYS_BACK ago and within the
    move horizon."""
    day, error = dates.check_day(conv, move_out_date, past_ok=True)
    if day is None:
        return "", f"NOT SAVED: {error}"
    first = billing.today(conv)
    if day < first - timedelta(days=MAX_DAYS_BACK):
        return "", (
            "Say: \"That's a while ago, so a colleague will need to sort out the account from that "
            'date. Would you like me to put you through?" A yes → hand the call off'
            "."
        )
    horizon = policy.move_horizon_days(conv)
    if day > first + timedelta(days=horizon):
        return "", (
            f"Say: \"I can set up a move up to {horizon} days ahead, so it's best to call us back "
            'nearer the time. Is there anything else I can help with?"'
        )
    return day.isoformat(), ""


def spell_postcode(value: str) -> str:
    """'07030' -> 'zero seven zero three zero'; 'SW1A 1AA' -> 'S W one A, one A A'."""
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    parts = str(value or "").upper().split()
    return ", ".join(
        " ".join(words[int(c)] if c.isdigit() else c for c in part if c.isalnum())
        for part in parts
    )


def readback_sentence(
    conv, iso: str, address: str, postcode: str, service: bool
) -> str:
    where = f"to {address}" if address else "with no new address yet"
    if address and postcode:
        where += f", {spell_postcode(postcode)}"
    supply = (
        "and you'd like us to supply the new address too"
        if service
        else "and you won't need us at the new address"
    )
    return f"So that's a move out {billing.say_on(conv, iso)}, {where}, {supply}."
