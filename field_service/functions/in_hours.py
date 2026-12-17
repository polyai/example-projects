from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions.utils import (
    day_ranges,
    day_value,
    open_at_minute,
    site_opening_hours,
    site_timezone,
)


@func_description("check if the call is within business hours")
def in_hours(conv: Conversation):
    """Whether the site is open now, from the `opening_hours` and `timezone` variant
    attributes. Split hours count in full, and a close at or before the open runs past
    midnight ("00:00-00:00" is open all day); see utils.day_ranges. A day missing from a
    filled-in list is closed.

    Blank or unreadable hours (no day with an open time) count as open: onboarding leaves
    `opening_hours` blank when
    it can't check them, and many field service lines take calls around the clock, so a
    caller is never shut out on hours nobody has set."""
    opening_hours = site_opening_hours(conv)
    if not any(day_ranges(v) for v in opening_hours.values()):
        conv.log.warning(
            "opening_hours variant attribute is blank or unreadable, treating as open"
        )
        return True

    timezone_name, timezone = site_timezone(conv)
    now = conv.state.datetime_now.astimezone(timezone)
    hours_str = day_value(opening_hours, now.date())
    conv.log.info(
        "Hours for today",
        date=now.date().isoformat(),
        hours=hours_str,
        timezone=timezone_name,
    )
    yesterday = day_ranges(day_value(opening_hours, now.date() - timedelta(days=1)))
    is_open = open_at_minute(
        day_ranges(hours_str), yesterday, now.hour * 60 + now.minute
    )
    conv.log.info("Hours check result", now=now.isoformat(), is_open=is_open)
    return is_open
