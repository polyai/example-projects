import datetime as dt

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import BookingService, HoursType
from functions.config_utils import (
    DAY_MINUTES,
    _clock,
    get_current_time,
    parse_opening_hours,
)

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

NOT_CONFIGURED = (
    "HOURS NOT LISTED: give opening hours only if they're in your knowledge base for this restaurant; otherwise "
    "say you don't have the opening hours to hand. Never guess a time or say we're closed, and a "
    "missing fact doesn't call for a transfer."
)


def _say_time(t: dt.time) -> str:
    hour = t.hour % 12 or 12
    suffix = "am" if t.hour < 12 else "pm"
    if t.hour == 0 and t.minute == 0:
        return "midnight"
    if t.hour == 12 and t.minute == 0:
        return "noon"
    return f"{hour}{suffix}" if t.minute == 0 else f"{hour}:{t.minute:02d}{suffix}"


def _say_intervals(intervals) -> str:
    if not intervals:
        return "closed"
    return " and ".join(
        "open all day"
        if start == 0 and end >= DAY_MINUTES
        else f"{_say_time(i['open'])} to {_say_time(i['close'])}"
        for i, (start, end) in zip(
            intervals, BookingService._minute_ranges(intervals), strict=True
        )
    )


def _intervals_on(hours: dict, day: dt.date):
    return BookingService._lookup_special_or_regular_intervals(hours, day)


def _last_night_closes(hours: dict, at: dt.datetime) -> list[dt.time]:
    """The closing times of the night before's hours when they are still running, else []."""
    last_night = _intervals_on(hours, at.date() - dt.timedelta(days=1))
    return [
        _clock(end)
        for _, end in BookingService._minute_ranges(last_night)
        if at.hour * 60 + at.minute < end - DAY_MINUTES
    ]


def _started_today(intervals, at: dt.datetime) -> bool:
    """Whether one of the day's own openings is running."""
    minute = at.hour * 60 + at.minute
    return any(
        start <= minute < end for start, end in BookingService._minute_ranges(intervals)
    )


def _say_day(hours: dict, at: dt.datetime, is_today: bool) -> str | None:
    """The hours on at's date as said aloud; None when that day isn't listed.

    The night before's come first while they're the ones running, so the model doesn't give
    today's closing time for them. Another day says them only when it has no hours of its own.
    """
    intervals = _intervals_on(hours, at.date())
    if intervals is None:
        return None
    said = _say_intervals(intervals)
    last_night = _last_night_closes(hours, at)
    if last_night and not (_started_today(intervals, at) if is_today else intervals):
        return f"open until {_say_time(max(last_night))} from the night before, then {said}"
    return said


BAD_DATE = (
    'The date must be YYYY-MM-DD (or "-" for today). Work out the date the caller means '
    "from today's date and the upcoming dates you were given, then call again."
)


def _requested_day(today: dt.date, date: str):
    """The model's ISO date, today for "-", or None when it isn't a YYYY-MM-DD date."""
    value = str(date or "").strip()
    if value == "-":
        return today
    try:
        return dt.date.fromisoformat(value) if len(value) == 10 else None
    except ValueError:
        return None


def _week(hours: dict) -> str:
    """Each listed weekday's own hours as said aloud, read like _intervals_on: a span running on
    past midnight is one span on the day it starts (Saturday 6pm to 2am), not repeated as the
    next day's hours."""
    return "; ".join(
        f"{name.capitalize()} "
        + _say_intervals(
            BookingService._resolve_display_intervals(
                hours[name], hours.get(DAYS[(i + 1) % 7])
            )
        )
        for i, name in enumerate(DAYS)
        if name in hours
    )


@func_description(
    "Get the restaurant's opening hours for the day the caller asks about, the whole week, and whether it's open right now. Call it whenever they ask when we're open or closed."
)
@func_parameter(
    "date",
    'The day they asked about as YYYY-MM-DD (work it out from today\'s date); "-" for today or the week.',
)
def get_opening_hours(conv: Conversation, date: str):
    hours = parse_opening_hours(conv, HoursType.OPENING_HOURS)
    if not hours:
        return NOT_CONFIGURED
    now = get_current_time(conv)
    today = now.date()
    day = _requested_day(today, date)
    if day is None:
        return BAD_DATE
    if day < today:
        return (
            f"{day.isoformat()} has already passed. Check which upcoming day the caller means, "
            "then call again with that date."
        )
    intervals = _intervals_on(hours, day)
    if intervals is None:
        return NOT_CONFIGURED
    is_today = day == today
    at = now.replace(tzinfo=None) if is_today else dt.datetime.combine(day, dt.time(0))
    # The weekday goes with the date so the model can check it is the day the caller meant.
    label = "today" if is_today else day.strftime("%A %B %-d")
    lines = [f"Opening hours {label}: {_say_day(hours, at, is_today)}."]
    if is_today:
        open_now = _started_today(intervals, at) or _last_night_closes(hours, at)
        lines.append(f"Open right now: {'yes' if open_now else 'no'}.")
    # A closed restaurant has no kitchen or bar hours to give, even while last night's hours
    # are still running.
    for kind in (HoursType.KITCHEN_HOURS, HoursType.BAR_HOURS) if intervals else ():
        if said := _say_day(parse_opening_hours(conv, kind), at, is_today):
            name = kind.value.split("_")[0].capitalize()
            lines.append(f"{name} hours {label}: {said}.")
    lines.append(f"Regular week: {_week(hours)}.")
    lines.append(
        "Give only what they asked about, in your own words. For kitchen, bar or holiday hours "
        "not shown here, use what's in your knowledge base for this restaurant, otherwise say you don't have "
        "them. Table availability comes from the booking tools, not these hours."
    )
    return "\n".join(lines)
