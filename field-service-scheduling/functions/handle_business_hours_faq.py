from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions.in_hours import in_hours
from functions.utils import (
    DAY_MINUTES,
    HOURS_NOT_TO_HAND,
    day_hours_sentence,
    day_ranges,
    day_value,
    next_opening,
    open_until,
    site_hours_utterance,
    site_now,
    site_opening_hours,
)


def _say_close(minute: int) -> str:
    """'7 tonight', '2 today', 'midnight tonight', '2 tomorrow morning' for a close that many
    minutes after today's midnight."""
    h, m = divmod(minute, 60)
    if h >= 24:
        if (h, m) == (24, 0):
            return "midnight tonight"
        h -= 24
        return f"{h % 12 or 12}{f':{m:02d}' if m else ''} tomorrow morning"
    if (h, m) == (12, 0):
        return "noon today"
    h12 = h % 12 or 12
    said = f"{h12}:{m:02d}" if m else f"{h12}"
    return f"{said} tonight" if h >= 17 else f"{said} today"


@func_description(
    "The caller asks about the office's opening hours, or whether we're open now. Office hours aren't visit windows: 'when can a technician come?' is a booking."
)
@func_parameter(
    "day_asked",
    "The day they asked about as YYYY-MM-DD (blank for today); 'now' if they asked whether we're open now; 'week' only if they asked for the whole week.",
)
def handle_business_hours_faq(conv: Conversation, day_asked: str):
    if not site_hours_utterance(conv):
        return (
            f'Say: "{HOURS_NOT_TO_HAND}" If they need the hours, offer to put them through to a '
            "colleague. Never say we're closed, and don't "
            "give or guess any times. Booking works as "
            "normal. Then carry on with anything you were in the middle of."
        )
    asked = str(day_asked or "").strip().lower()
    now = site_now(conv)
    if asked == "week":
        return (
            f"Tell the caller: {site_hours_utterance(conv)} Then carry on with anything you were "
            "in the middle of."
        )
    if asked == "now":
        if in_hours(conv):
            closes = open_until(conv)
            if closes == DAY_MINUTES * 2:
                line = "Yes, we're open now: we're open 24 hours today."
            elif closes is None:
                line = "Yes, we're open now."
            else:
                line = f"Yes, we're open now, until {_say_close(closes)}."
        else:
            opening = next_opening(conv)
            line = "No, we're closed right now." + (
                f" We're open again {opening}." if opening else ""
            )
        return f'Say exactly: "{line}" Then carry on with anything you were in the middle of.'
    day = now.date()
    if asked:
        try:
            day = date.fromisoformat(asked) if len(asked) == 10 else None
        except ValueError:
            day = None
        if day is None:
            return (
                f"NOT A DAY: day_asked {day_asked!r} must be a YYYY-MM-DD date, 'now', 'week', or "
                "blank for today. Work out the date they asked about and call again with it."
            )
    fact = day_hours_sentence(conv, day)
    ranges = day_ranges(day_value(site_opening_hours(conv), day))
    if (
        day == now.date()
        and ranges
        and not any(b - a >= DAY_MINUTES for a, b in ranges)
    ):
        fact += f" We close at {_say_close(ranges[-1][1])}."
    looked_up = f"{day.strftime('%A')} {day.day} {day.strftime('%B')}"
    return (
        f"The hours they asked about ({looked_up}): {fact} Answer only what they asked, in one short sentence "
        '("We\'re open until 7 tonight."). Give the whole week only if they ask for it. Then '
        "carry on with anything you were in the middle of."
    )
