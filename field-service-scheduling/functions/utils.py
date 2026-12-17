"""Site facts from the variant: opening hours, timezone and other attributes.

Opening hours and timezone are variant attributes so that the per-site values
onboarding writes reach the agent.
"""

import re
from datetime import datetime, time, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions.clock import local_now

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEFAULT_TIMEZONE = "America/Chicago"
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Dashes onboarding or a person may write between two times: figure dash, en dash, em dash,
# minus sign and the like. Every one becomes a hyphen as the attribute is read.
_DASHES = re.compile(r"\s*[\u2010-\u2015\u2212\uFE58\uFE63\uFF0D-]\s*")
# Said instead of the hours when `opening_hours` is blank or unreadable. Never a default
# schedule or a made-up time.
HOURS_NOT_TO_HAND = "I'm sorry, I don't have our opening hours in front of me."

SPOKEN_TIMEZONES = {
    "America/New_York": "eastern time",
    "America/Detroit": "eastern time",
    "America/Indiana/Indianapolis": "eastern time",
    "America/Toronto": "eastern time",
    "US/Eastern": "eastern time",
    "America/Chicago": "central time",
    "US/Central": "central time",
    "America/Denver": "mountain time",
    "America/Boise": "mountain time",
    "America/Phoenix": "mountain time",
    "US/Mountain": "mountain time",
    "America/Los_Angeles": "pacific time",
    "America/Vancouver": "pacific time",
    "US/Pacific": "pacific time",
    "America/Anchorage": "Alaska time",
    "Pacific/Honolulu": "Hawaii time",
    "Europe/London": "UK time",
}


def variant_attr(conv, name: str, default: str = ""):
    """A variant attribute, or `default` when it is missing or blank."""
    value = getattr(conv.variant, name, None) if conv.variant else None
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    return value.strip() if isinstance(value, str) else value


def site_timezone(conv) -> tuple[str, ZoneInfo]:
    """The site's IANA timezone from the `timezone` variant attribute."""
    name = variant_attr(conv, "timezone", DEFAULT_TIMEZONE)
    try:
        return name, ZoneInfo(name)
    except Exception as e:
        conv.log.warning(
            "Invalid timezone variant attribute", timezone=name, error=str(e)
        )
        return DEFAULT_TIMEZONE, ZoneInfo(DEFAULT_TIMEZONE)


# Opening-hours ranges. The same block is in every template with out-of-hours handling: keep
# the copies identical.
_TIME_RANGE = re.compile(
    r"(\d{1,2}):(\d{2})\s*[-\u2010-\u2015\u2212\u2043\ufe58\ufe63\uff0d]\s*(\d{1,2}):(\d{2})"
)
DAY_MINUTES = 24 * 60


def day_ranges(value) -> list[tuple[int, int]]:
    """One day's hours as (open, close) minutes after midnight, in order: "09:00-12:00;
    13:00-18:00" is [(540, 720), (780, 1080)]. A close at or before the open is past midnight,
    so "22:00-02:00" closes at 2am the next day and "00:00-00:00" (24/7) is open all day;
    "24:00" is midnight. [] for "closed" or anything without a time range."""
    ranges = []
    for h1, m1, h2, m2 in _TIME_RANGE.findall(str(value or "")):
        start, end = int(h1) * 60 + int(m1), int(h2) * 60 + int(m2)
        if int(m1) > 59 or int(m2) > 59 or start >= DAY_MINUTES or end > DAY_MINUTES:
            continue
        ranges.append((start, end if end > start else end + DAY_MINUTES))
    return sorted(ranges)


def open_at_minute(today, yesterday, minute: int) -> bool:
    """Open `minute` minutes after midnight, from today's ranges and yesterday's (which may run
    past midnight into today)."""
    return any(start <= minute < end for start, end in today) or any(
        minute < end - DAY_MINUTES for _start, end in yesterday
    )


_WEEKDAY_NAMES = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
_DAY_GROUPS = {
    "weekdays": range(5),
    "weekends": (5, 6),
    "weekend": (5, 6),
    "daily": range(7),
}
_DAY_LIST = re.compile(r"\s*(?:,|&|/|\band\b)\s*")
_DAY_SPAN = re.compile(
    r"\s*(?:\bto\b|\bthrough\b|\bthru\b|[-\u2010-\u2015\u2212\u2043\ufe58\ufe63\uff0d])\s*"
)
_CLOSED = re.compile(r"\s*(?:closed?)?\s*\.?\s*", re.IGNORECASE)


def _weekday(word: str) -> int | None:
    word = word.strip().rstrip(".").lower()
    if word.endswith("s") and word[:-1] in _WEEKDAY_NAMES:
        word = word[:-1]
    hits = [i for i, name in enumerate(_WEEKDAY_NAMES) if name.startswith(word)]
    return hits[0] if len(word) >= 3 and len(hits) == 1 else None


def line_days(key) -> list[int] | None:
    """The weekdays (Monday is 0) an hours line is for: "Monday" or "Mon" is [0], "Mon-Fri",
    "Monday to Friday" or "Weekdays" is [0..4], "Sat & Sun" is [5, 6] and "Fri-Mon" wraps.
    None when the key isn't a day, a range of days or a list of them."""
    text = str(key or "").strip().lower()
    if text in _DAY_GROUPS:
        return list(_DAY_GROUPS[text])
    days: set[int] = set()
    for part in _DAY_LIST.split(text):
        ends = [_weekday(end) for end in _DAY_SPAN.split(part)]
        if None in ends or len(ends) > 2:
            return None
        first, last = ends[0], ends[-1]
        days.update((first + i) % 7 for i in range((last - first) % 7 + 1))
    return sorted(days) or None


def readable_hours(value) -> bool:
    """A day's value the hours can use: a time range, "closed" or nothing (closed). Anything
    else makes the whole hours text unknown, never a closed day on a guess."""
    return bool(day_ranges(value)) or bool(_CLOSED.fullmatch(str(value or "")))


def normalize_dashes(value: str) -> str:
    """'07:00 – 19:00' or '07:00—19:00' -> '07:00-19:00': any dash, spaced or not, as a hyphen."""
    return _DASHES.sub("-", str(value or ""))


def parse_opening_hours(text) -> dict:
    """Parse the `opening_hours` attribute into {"monday": "07:00-19:00", ...}.

    One line per day, e.g. "Monday: 07:00-19:00" or "Sunday: closed"; a line can cover
    several days ("Mon-Fri: 07:00-19:00", see line_days). A line keyed by a date
    ("2026-12-25: closed") overrides that date. A day's value can hold split hours and hours
    past midnight (see day_ranges). Days not listed are closed. {} (unknown) when any
    non-blank line can't be read. The one place hours text is read: an en dash, em dash,
    figure dash or minus sign, with or without spaces, becomes a hyphen here, so every caller
    (the hours FAQ, in_hours, next_opening) sees "07:00-19:00".
    """
    if isinstance(text, dict):
        items = [(key, ":", value) for key, value in text.items()]
    else:
        items = [
            line.partition(":") for line in str(text or "").splitlines() if line.strip()
        ]
    hours = {}
    for key, sep, value in items:
        key, value = str(key).strip().lower(), normalize_dashes(str(value).strip())
        days = (
            [key] if _ISO_DATE.match(key) else [DAYS[d] for d in line_days(key) or []]
        )
        if not sep or not days or not readable_hours(value):
            return {}
        for day in days:
            hours[day] = value if day_ranges(value) else "closed"
    return hours


def site_opening_hours(conv) -> dict:
    return parse_opening_hours(variant_attr(conv, "opening_hours"))


def spoken_timezone(timezone_name: str) -> str:
    return SPOKEN_TIMEZONES.get(timezone_name, "local time")


def _fmt_time(t: str) -> str:
    h, m = map(int, t.strip().split(":"))
    if h in (0, 24) and m == 0:
        return "midnight"
    if h == 12 and m == 0:
        return "noon"
    period = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d}{period}" if m else f"{h12}{period}"


def _hhmm(minutes: int) -> str:
    return f"{minutes % DAY_MINUTES // 60:02d}:{minutes % 60:02d}"


def _fmt_hours(hours: str) -> str:
    ranges = day_ranges(hours)
    if any(end - start >= DAY_MINUTES for start, end in ranges):
        return "24 hours"
    return " and ".join(
        f"{_fmt_time(_hhmm(a))} to {_fmt_time(_hhmm(b))}" for a, b in ranges
    )


def _fmt_day_range(days: list[str]) -> str:
    if len(days) == 1:
        return days[0].capitalize()
    return f"{days[0].capitalize()} through {days[-1].capitalize()}"


def opening_hours_utterance(
    opening_hours: dict, timezone_name: str = DEFAULT_TIMEZONE
) -> str:
    """Turn parsed opening hours into a spoken sentence.

    Consecutive days with the same hours are grouped into ranges; closed days
    break a range, so Mon and Wed open with Tue closed never becomes "Monday
    through Wednesday".

    Example: {"monday": "07:00-19:00", "tuesday": "07:00-19:00", "saturday": "07:00-16:00"}
    with America/Chicago -> "We're open Monday through Tuesday 7am to 7pm, and
    Saturday 7am to 4pm, central time."

    Returns an empty string when no day has hours.
    """
    schedule = [(d, str(opening_hours.get(d, "closed"))) for d in DAYS]
    groups = []
    for hours, items in groupby(schedule, key=lambda x: x[1]):
        if not day_ranges(hours):
            continue
        groups.append(([d for d, _ in items], hours))
    if not groups:
        return ""

    parts = [f"{_fmt_day_range(days)} {_fmt_hours(hours)}" for days, hours in groups]
    if len(parts) == 1:
        listing = parts[0]
    elif len(parts) == 2:
        listing = f"{parts[0]}, and {parts[1]}"
    else:
        listing = f"{', '.join(parts[:-1])}, and {parts[-1]}"
    return f"We're open {listing}, {spoken_timezone(timezone_name)}."


def site_hours_utterance(conv) -> str:
    """The site's opening hours as a sentence, or "" if not set or unreadable."""
    try:
        name, _ = site_timezone(conv)
        return opening_hours_utterance(site_opening_hours(conv), name)
    except Exception as e:
        conv.log.warning("Could not build opening hours utterance", error=str(e))
        return ""


def _clock(t: str) -> str:
    """'07:00' -> '7', '19:30' -> '7:30', '12:00' -> 'noon': how a time is said in a sentence."""
    h, m = map(int, t.strip().split(":"))
    if h in (0, 24) and m == 0:
        return "midnight"
    if h == 12 and m == 0:
        return "noon"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d}" if m else f"{h12}"


def _span(hours: str):
    """'07:00-19:00' -> ('07:00', '19:00'), the first open and the last close of the day; None
    for a closed or unreadable day."""
    ranges = day_ranges(hours)
    return (
        (_hhmm(ranges[0][0]), _hhmm(max(end for _start, end in ranges)))
        if ranges
        else None
    )


def day_value(opening_hours: dict, day) -> str:
    """A date's line from the parsed hours, a dated line beating the weekday; "closed" if none."""
    return opening_hours.get(day.isoformat()) or opening_hours.get(
        DAYS[day.weekday()], "closed"
    )


def hours_on(opening_hours: dict, day) -> tuple[str, str] | None:
    """A date's opening hours as (open, close), a dated line beating the weekday; None if closed."""
    return _span(day_value(opening_hours, day))


def site_now(conv) -> datetime:
    _, tz = site_timezone(conv)
    now = conv.state.datetime_now
    return now.astimezone(tz) if isinstance(now, datetime) else local_now(conv, tz)


def next_opening(conv) -> str:
    """When the office next opens: 'today at 7', 'tomorrow at 7', 'on Monday at 8'. "" when the
    hours are blank or never open."""
    hours = site_opening_hours(conv)
    if not any(_span(v) for v in hours.values()):
        return ""
    now = site_now(conv)
    minute_now = now.hour * 60 + now.minute
    for ahead in range(8):
        day = (now + timedelta(days=ahead)).date()
        starts = [
            s for s, _e in day_ranges(day_value(hours, day)) if ahead or s > minute_now
        ]
        if not starts:
            continue
        when = (
            "today"
            if ahead == 0
            else "tomorrow"
            if ahead == 1
            else f"on {day.strftime('%A')}"
        )
        return f"{when} at {_clock(_hhmm(starts[0]))}"
    return ""


def say_day_ranges(ranges) -> str:
    """'open 24 hours', or every range: 'open from 9 to noon and from 1 to 6'."""
    if any(end - start >= DAY_MINUTES for start, end in ranges):
        return "open 24 hours"
    spans = " and ".join(
        f"from {_clock(_hhmm(a))} to {_clock(_hhmm(b))}" for a, b in ranges
    )
    return f"open {spans}"


def open_until(conv) -> int | None:
    """While open, the minute after today's midnight that the current range closes (over
    1440 past midnight); DAY_MINUTES * 2 for a range open all day; None when not open."""
    hours = site_opening_hours(conv)
    now = site_now(conv)
    minute = now.hour * 60 + now.minute
    for start, end in day_ranges(day_value(hours, now.date())):
        if start <= minute < end:
            return DAY_MINUTES * 2 if end - start >= DAY_MINUTES else end
    for start, end in day_ranges(day_value(hours, now.date() - timedelta(days=1))):
        if minute < end - DAY_MINUTES:
            return DAY_MINUTES * 2 if end - start >= DAY_MINUTES else end - DAY_MINUTES
    return None


def day_hours_sentence(conv, day) -> str:
    """One day's hours as a short sentence: 'On Saturday we're open from 8 to 4.', every range
    of split hours, and 'open 24 hours' for a day open all day."""
    hours = site_opening_hours(conv)
    ranges = day_ranges(day_value(hours, day))
    now = site_now(conv).date()
    name = (
        "today"
        if day == now
        else "tomorrow"
        if day == now + timedelta(days=1)
        else f"on {day.strftime('%A')}"
    )
    if not ranges:
        return f"We're closed {name}."
    return f"{name[0].upper() + name[1:]} we're {say_day_ranges(ranges)}."


@func_description("[UTIL] Site facts and opening hours helpers, not callable directly")
def utils(conv: Conversation):
    pass


def hours_until(conv, visit: dict) -> float | None:
    """Hours from now until the visit's window starts, in the site's timezone."""
    try:
        _, tz = site_timezone(conv)
        now = conv.state.datetime_now
        if not isinstance(now, datetime):
            return None  # start_function sets it on every call
        now = now.astimezone(tz)
        hour, minute = (int(x) for x in visit["start"].split(":"))
        starts = datetime.combine(
            datetime.fromisoformat(visit["date"]).date(), time(hour, minute), tzinfo=tz
        )
        return round((starts - now).total_seconds() / 3600, 1)
    except Exception:
        conv.log.warning("Could not work out the hours until the visit", exc_info=True)
        return None
