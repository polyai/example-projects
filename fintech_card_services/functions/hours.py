"""Customer-service hours from the variant: opening_hours and timezone.

opening_hours is one line per day, "Monday: 08:00-20:00" or "Sunday: closed", the
format onboarding writes per site. A day can have split hours ("09:00-12:00; 13:00-18:00"),
and a close at or before the open runs past midnight ("00:00-00:00" is 24 hours); see
day_ranges. A day missing from a filled-in list is closed. timezone is an IANA name, e.g. America/New_York.
Both are variant attributes, so per-site values written by onboarding reach the agent.

Onboarding leaves opening_hours blank when it can't check them, so the hours the rules use
and the hours the agent says are kept apart:
- Rules (the out-of-hours transfer check) use is_open. Blank or unreadable hours count as
  open: card lines often run around the clock, and a guessed closure would turn away a lost
  or stolen card call, so there is no default schedule.
- The agent says spoken_hours and hours_note. With blank or unreadable hours they say the
  hours aren't to hand and never give a time. The attribute itself stays blank.
"""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions.clock import local_now

DEFAULT_TIMEZONE = "America/New_York"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# Onboarding and people write ranges with an en dash, em dash, figure dash or minus sign
# ("08:00–20:00"); they become a hyphen where the attribute is read, so every reader agrees.
_DASHES = str.maketrans({"\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-"})


@func_description("[UTIL] Opening hours helpers, not callable directly")
def hours(conv: Conversation):
    return "Opening hours module."


def timezone(conv) -> ZoneInfo:
    name = (getattr(conv.variant, "timezone", "") or "").strip() if conv.variant else ""
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except Exception:
        conv.log.warning("Invalid timezone attribute, using default", timezone=name)
        return ZoneInfo(DEFAULT_TIMEZONE)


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


def parse(text: str) -> dict[str, list[tuple[int, int]]]:
    """{"monday": [(480, 1200)], "sunday": []}, as day_ranges; a line can cover several days
    ("Mon-Fri: 08:00-20:00", see line_days) and days not listed count as closed. Any non-blank
    line that can't be read makes every day closed, which `readable` treats as unknown."""
    schedule = {day: [] for day in DAYS}
    for line in str(text or "").splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        days = line_days(key)
        if not sep or days is None or not readable_hours(value):
            return {day: [] for day in DAYS}
        for day in days:
            schedule[DAYS[day]] = day_ranges(value)
    return schedule


def normalise(text: str) -> str:
    """Every dash in a time range as a hyphen: 'Monday: 07:00 – 19:00' -> 'Monday: 07:00 - 19:00'."""
    return str(text or "").translate(_DASHES)


def _text(conv) -> str:
    """The opening_hours attribute: the one place it's read, with its dashes normalised."""
    raw = getattr(conv.variant, "opening_hours", "") if conv.variant else ""
    return normalise(raw).strip()


def readable(text: str) -> bool:
    """True when at least one day has an open time. Blank or unreadable hours (none does) are
    never treated as closed."""
    return any(parse(text).values())


def known_open(conv, now: datetime | None = None) -> bool | None:
    """True/False from the variant's hours; None when they are blank or unreadable."""
    text = _text(conv)
    if not readable(text):
        return None
    now = now or local_now(conv, timezone(conv))
    schedule = parse(text)
    today, yesterday = DAYS[now.weekday()], DAYS[now.weekday() - 1]
    return open_at_minute(
        schedule[today], schedule[yesterday], now.hour * 60 + now.minute
    )


def is_open(conv, now: datetime | None = None) -> bool:
    """For the rules: blank or unreadable hours count as open, never closed."""
    state = known_open(conv, now)
    return True if state is None else state


def spoken_website(conv) -> str:
    """'www.polycard.com' -> 'polycard dot com'."""
    site = (
        (getattr(conv.variant, "website_url", "") or "").strip() if conv.variant else ""
    )
    site = re.sub(r"^(https?://)?(www\.)?", "", site, flags=re.IGNORECASE).rstrip("/")
    return site.replace(".", " dot ")


def say_time(minutes: int) -> str:
    """480 -> '8am', 1050 -> '5:30pm', 0 or 1440 -> 'midnight'."""
    hour, minute = divmod(minutes % DAY_MINUTES, 60)
    if (hour, minute) == (0, 0):
        return "midnight"
    suffix = "am" if hour < 12 else "pm"
    hour12 = hour % 12 or 12
    return f"{hour12}{'' if minute == 0 else f':{minute:02d}'}{suffix}"


def _day_hours(ranges) -> str:
    if not ranges:
        return "closed"
    if any(end - start >= DAY_MINUTES for start, end in ranges):
        return "24 hours"
    return " and ".join(f"{say_time(a)} to {say_time(b)}" for a, b in ranges)


def spoken_hours(conv, now: datetime | None = None) -> str:
    """The hours for the contact topic: today first, then the week; or that they aren't to
    hand, with the website. Never a time when the hours are blank."""
    text = _text(conv)
    if readable(text):
        now = now or local_now(conv, timezone(conv))
        schedule = parse(text)
        today = DAYS[now.weekday()]
        week = "; ".join(f"{d.title()} {_day_hours(schedule[d])}" for d in DAYS)
        return (
            f"Today ({today.title()}): {_day_hours(schedule[today])}. The week: {week}. "
            f"(Times are {timezone(conv)} time.)"
        )
    site = spoken_website(conv)
    online = f", but you'll find them at {site}" if site else ""
    return f"I'm afraid I don't have our exact hours to hand{online}."


def next_opening(conv, now: datetime | None = None) -> str:
    """When the team is next open, as said: '8 tomorrow morning', '9 on Saturday morning',
    '1 this afternoon'. Empty when the hours are blank or there's no opening in the week."""
    text = _text(conv)
    if not readable(text):
        return ""
    now = now or local_now(conv, timezone(conv))
    schedule = parse(text)
    minute_now = now.hour * 60 + now.minute
    for ahead in range(8):
        day = DAYS[(now.weekday() + ahead) % 7]
        for start, _end in schedule[day]:
            if ahead == 0 and start <= minute_now:
                continue
            hour, minute = divmod(start, 60)
            clock = f"{hour % 12 or 12}{'' if minute == 0 else f':{minute:02d}'}"
            part = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
            if ahead == 0:
                return (
                    f"{clock} this {part}"
                    if part != "evening"
                    else f"{clock} this evening"
                )
            if ahead == 1:
                return f"{clock} tomorrow {part}"
            return f"{clock} on {day.title()} {part}"
    return ""


def hours_note(conv, now: datetime | None = None) -> str:
    state = known_open(conv, now)
    if state is None:
        return "You don't have the exact opening hours to hand, so never guess a time or day."
    return (
        "Our customer service team is open right now."
        if state
        else "Our customer service team is closed right now."
    )
