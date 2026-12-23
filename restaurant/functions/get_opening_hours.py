import datetime as dt

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import BookingService, HoursType
from functions.config_utils import get_current_time, parse_opening_hours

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
        f"{_say_time(i['open'])} to {_say_time(i['close'])}" for i in intervals
    )


def _intervals_on(hours: dict, day: dt.date):
    for key in (day.isoformat(), day.strftime("%m-%d"), DAYS[day.weekday()]):
        if key in hours:
            return hours[key]
    return None


def _day_spans(hours: dict, day: dt.date):
    """The day's own intervals as said aloud: one that runs on past midnight (closing at 23:59,
    carried on by the next day's from_previous_day interval) is one span, e.g. 11:30am to 2am.
    None when the day isn't listed."""
    intervals = _intervals_on(hours, day)
    if intervals is None:
        return None
    following = _intervals_on(hours, day + dt.timedelta(days=1))
    return BookingService._resolve_display_intervals(intervals, following)


def _say_day(hours: dict, day: dt.date):
    """The day's hours as said aloud, or None when the day isn't listed. Hours carried on from
    the night before belong to that night's span; a day with nothing else is still open until
    they end."""
    spans = _day_spans(hours, day)
    if spans is None:
        return None
    carried = [i for i in _intervals_on(hours, day) if i.get("from_previous_day")]
    if carried and not spans:
        return f"open until {_say_time(carried[0]['close'])} from the night before, then closed"
    return _say_intervals(spans)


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
    """Each listed weekday's own hours as said aloud, read like _day_spans: a span running on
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
    said = _say_day(hours, day)
    # A closed restaurant has no kitchen or bar hours to give, even while last night's
    # hours are still running.
    closed = said == "closed"
    open_now = None
    if day == today:
        t = now.time().replace(tzinfo=None)
        # Last night's hours can still be running: yesterday's interval written past midnight
        # (18:00-02:00), or today's from_previous_day interval in the JSON format.
        last_night = [
            i["close"]
            for i in _intervals_on(hours, today - dt.timedelta(days=1)) or []
            if t < i["close"] <= i["open"]
        ] + [
            i["close"]
            for i in intervals
            if i.get("from_previous_day") and i["open"] <= t < i["close"]
        ]
        own_open = any(
            # A close of 23:59 is the JSON format's "to midnight".
            i["open"] <= t
            and (
                t < i["close"]
                or i["close"] <= i["open"]
                or i["close"] == dt.time(23, 59)
            )
            for i in intervals
            if not i.get("from_previous_day")
        )
        open_now = own_open or bool(last_night)
        # Said with today's hours, so the model doesn't give today's closing time for them;
        # once today's own hours have started, those are the ones that count.
        if last_night and not own_open and "night before" not in said:
            said = f"open until {_say_time(max(last_night))} from the night before, then {said}"
    # The weekday goes with the date so the model can check it is the day the caller meant.
    label = "today" if day == today else day.strftime("%A %B %-d")
    lines = [f"Opening hours {label}: {said}."]
    if day == today:
        lines.append(f"Open right now: {'yes' if open_now else 'no'}.")
    for kind in () if closed else (HoursType.KITCHEN_HOURS, HoursType.BAR_HOURS):
        other = parse_opening_hours(conv, kind)
        other_day = _say_day(other, day) if other else None
        if other_day is not None:
            name = kind.value.split("_")[0].capitalize()
            lines.append(f"{name} hours {label}: {other_day}.")
    lines.append(f"Regular week: {_week(hours)}.")
    lines.append(
        "Give only what they asked about, in your own words. For kitchen, bar or holiday hours "
        "not shown here, use what's in your knowledge base for this restaurant, otherwise say you don't have "
        "them. Table availability comes from the booking tools, not these hours."
    )
    return "\n".join(lines)
