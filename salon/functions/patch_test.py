"""When a first color's patch test is due, said in words.

The test is due 48 hours before the color (bookings.PATCH_TEST_HOURS). A caller can only
walk in while the salon is open, so the deadline is the last open moment at or before that
point: "Saturday, October 17th at 5pm", never a Sunday or 3am. With the hours unknown it
uses the unspoken slot default, like the slot calendar.
"""

from datetime import datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import bookings, hours


@func_description("[UTIL] Patch test deadline helper, not callable directly")
def patch_test(conv: Conversation):
    return "Patch test helper module."


def deadline(conv, day_iso: str, start: str) -> str:
    due = datetime.fromisoformat(f"{day_iso}T{start}") - timedelta(
        hours=bookings.PATCH_TEST_HOURS
    )
    for back in range(8):
        day = due.date() - timedelta(days=back)
        limit = due.hour * 60 + due.minute if back == 0 else 24 * 60
        ends = [
            min(close, limit)
            for opens, close in hours.slot_shifts(conv, day)
            if opens < limit
        ]
        if ends:
            return bookings.say_when(conv, day.isoformat(), bookings.hhmm(max(ends)))
    return bookings.say_when(
        conv, due.date().isoformat(), bookings.hhmm(due.hour * 60 + due.minute)
    )


def tell(conv, day_iso: str, start: str) -> str:
    """The sentence the caller hears after booking a first color."""
    return (
        f"You'll need a patch test before your color, no later than "
        f"{deadline(conv, day_iso, start)}."
    )
