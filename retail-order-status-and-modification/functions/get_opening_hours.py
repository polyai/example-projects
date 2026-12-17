from _gen import *  # <AUTO GENERATED>
from functions import sms
from functions.in_hours import in_hours
from functions.store_info import attr
from functions.utils import (
    DAY_MINUTES,
    DAYS,
    day_hours,
    hours_not_to_hand,
    next_opening,
    now_local,
    open_now,
    spoken_time,
    variant_opening_hours,
)


def _not_to_hand(conv, record: bool) -> str:
    """The line for hours we don't have, with the website offer when there's a website. The
    offer is recorded only when it's the answer (blank hours)."""
    say = hours_not_to_hand(conv)
    if attr(conv, "website_url"):
        say += " " + (
            sms.offer(conv, "website")
            if record
            else "Would you like me to text you the link?"
        )
    return say


@func_description(
    "Get this store's opening hours: today's, whether it's open now, and the week. Call it whenever the caller asks when the store is open."
)
def get_opening_hours(conv: Conversation):
    hours = variant_opening_hours(conv)
    unknown = _not_to_hand(conv, record=not hours)
    follow = (
        " On a yes to the text offer: start_send_sms with sms_id='website', caller_agreed='true'."
        if attr(conv, "website_url")
        else ""
    )
    if not hours:
        return f'HOURS NOT KNOWN. Say: "{unknown}" Never give times or say we\'re closed.{follow}'
    now = now_local(conv)
    today = DAYS[now.weekday()]
    today_hours = day_hours(hours, today)
    if in_hours(conv):
        span = open_now(hours, now)
        if not span or span[1] - span[0] >= DAY_MINUTES:
            now_line = "Open now, 24 hours today."
        else:
            close = f"{span[1] % DAY_MINUTES // 60:02d}:{span[1] % 60:02d}"
            now_line = f"Open now, until {spoken_time(close, 'today')}."
    else:
        back = next_opening(conv, hours)
        now_line = f"Closed now; opens at {back}." if back else "Closed now."
    week = "; ".join(f"{d.capitalize()} {day_hours(hours, d)}" for d in DAYS)
    return (
        f"Today is {today.capitalize()}: {today_hours}. {now_line} The week, only if they ask "
        f"about another day: {week}.{follow}"
    )
