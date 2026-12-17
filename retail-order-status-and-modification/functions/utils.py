import re
from datetime import datetime, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions.clock import local_now

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEFAULT_TIMEZONE = "America/New_York"
# Dashes onboarding or a person may write between two times: en dash, em dash, figure dash,
# minus sign, hyphen and non-breaking hyphen. All are read as a plain hyphen.
_DASHES = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2212]")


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


def variant_timezone(conv) -> str:
    """The variant's timezone attribute, if it's a valid zone; else the default."""
    name = (
        str(getattr(conv.variant, "timezone", "") or "").strip() if conv.variant else ""
    )
    try:
        ZoneInfo(name)
        return name
    except Exception:
        if name:
            conv.log.warning("Invalid timezone attribute", timezone=name)
        return DEFAULT_TIMEZONE


def parse_opening_hours(text: str) -> dict:
    """'Monday: 10:00-21:00' lines (one day per line, or 'closed') -> {'monday': '10:00-21:00'}.
    A line can cover several days ('Mon-Fri: 10:00-21:00', see line_days). A day can have
    split hours ('09:00-12:00;13:00-18:00') and hours past midnight (see day_ranges). A day
    missing from a filled-in list is closed. {} (unknown) when any non-blank line can't be
    read. Any dash between the times ('07:00–19:00', '07:00 — 19:00') reads as a hyphen, so
    every caller gets '07:00-19:00'."""
    hours = {}
    for line in _DASHES.sub("-", str(text or "")).splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        days = line_days(key)
        value = re.sub(r"\s+", "", value.lower())
        if not sep or days is None or not readable_hours(value):
            return {}
        for day in days:
            hours[DAYS[day]] = value if day_ranges(value) else "closed"
    return hours


def ranges_on(hours: dict, day: str) -> list[tuple[int, int]]:
    """A parsed day's day_ranges: [] when closed or not listed."""
    return day_ranges(hours.get(day))


def variant_opening_hours(conv) -> dict:
    """The variant's opening_hours, parsed; {} when blank or unreadable (no day with an open
    time)."""
    hours = parse_opening_hours(
        getattr(conv.variant, "opening_hours", "") if conv.variant else ""
    )
    return hours if any(day_ranges(v) for v in hours.values()) else {}


def hours_not_to_hand(conv) -> str:
    """What the agent says when it has no hours for the day asked about. Never a guessed time;
    points to the website only when the variant has one."""
    website = (
        str(getattr(conv.variant, "website_url", "") or "").strip()
        if conv.variant
        else ""
    )
    if website:
        return (
            "I don't have our exact opening hours to hand, but they're on our website."
        )
    return "I don't have our exact opening hours to hand."


def _hm(t: str) -> tuple[int, int]:
    h, m = map(int, t.split(":"))
    return h, m


def _hhmm(minutes: int) -> str:
    return f"{minutes % DAY_MINUTES // 60:02d}:{minutes % 60:02d}"


def fmt_time(t: str) -> str:
    """'21:00' -> '9pm', '10:30' -> '10:30am', '00:00' or '24:00' -> 'midnight'."""
    h, m = _hm(t)
    if h % 24 == 0 and m == 0:
        return "midnight"
    period = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d}{period}" if m else f"{h12}{period}"


def _fmt_hours(hours: str) -> str:
    ranges = day_ranges(hours)
    if any(end - start >= DAY_MINUTES for start, end in ranges):
        return "24 hours"
    return " and ".join(
        f"{fmt_time(_hhmm(a))} to {fmt_time(_hhmm(b))}" for a, b in ranges
    )


def spoken_time(t: str, when: str) -> str:
    """'10:00', 'tomorrow' -> '10 tomorrow morning'; '21:00', 'today' -> '9 tonight'."""
    h, m = _hm(t)
    if h % 24 == 0 and m == 0:
        return (
            "midnight"
            if when == "today"
            else f"midnight {when}"
            if when == "tomorrow"
            else f"midnight on {when}"
        )
    clock = f"{h % 12 or 12}" + (f":{m:02d}" if m else "")
    part = "morning" if h < 12 else "afternoon" if h < 17 else "evening"
    if when == "today":
        return f"{clock} tonight" if part == "evening" else f"{clock} this {part}"
    if when == "tomorrow":
        return f"{clock} tomorrow {'night' if part == 'evening' else part}"
    return f"{clock} on {when} {part}"


def now_local(conv) -> datetime:
    timezone = ZoneInfo(variant_timezone(conv))
    return (conv.state.datetime_now or local_now(conv, timezone)).astimezone(timezone)


def next_opening(conv, hours: dict) -> str:
    """When the store next opens, said for a caller ('10 tomorrow morning'), or '' when the
    hours don't say."""
    now = now_local(conv)
    for offset in range(8):
        day = now + timedelta(days=offset)
        span = hours.get(DAYS[day.weekday()])
        minute_now = now.hour * 60 + now.minute
        starts = [s for s, _e in day_ranges(span) if offset or s > minute_now]
        if not starts:
            continue
        when = (
            "today"
            if offset == 0
            else "tomorrow"
            if offset == 1
            else day.strftime("%A")
        )
        return spoken_time(_hhmm(starts[0]), when)
    return ""


def opening_hours_utterance(opening_hours: dict) -> str:
    """{'monday': '10:00-21:00', ...} -> "Monday through Saturday 10am to 9pm, and Sunday 11am
    to 6pm." Consecutive days with the same hours are grouped; closed days (and days not
    listed, which are closed) break a range and are left out. Returns '' when there are no hours."""
    schedule = [(d, opening_hours.get(d, "unknown")) for d in DAYS]
    groups = []
    for hours, items in groupby(schedule, key=lambda x: x[1]):
        if hours in ("closed", "unknown"):
            continue
        groups.append(([d for d, _ in items], hours))
    if not groups:
        return ""
    parts = [
        f"{days[0].capitalize()}"
        + (f" through {days[-1].capitalize()}" if len(days) > 1 else "")
        + f" {_fmt_hours(hours)}"
        for days, hours in groups
    ]
    if len(parts) == 1:
        return f"{parts[0]}."
    return f"{', '.join(parts[:-1])}, and {parts[-1]}."


def open_now(hours: dict, now: datetime) -> tuple[int, int] | None:
    """The range the store is open in right now, as minutes from today's midnight, or None."""
    minute = now.hour * 60 + now.minute
    for start, end in ranges_on(hours, DAYS[now.weekday()]):
        if start <= minute < end:
            return start, end
    for start, end in ranges_on(hours, DAYS[now.weekday() - 1]):
        if minute < end - DAY_MINUTES:
            return start - DAY_MINUTES, end - DAY_MINUTES
    return None


def day_hours(opening_hours: dict, day: str) -> str:
    """'10am to 9pm', or 'closed' for a day listed as closed or not listed."""
    span = opening_hours.get(day)
    return _fmt_hours(span) if span and day_ranges(span) else "closed"


@func_description("[UTIL] Opening hours helpers, not callable directly")
def utils(conv: Conversation):
    pass
