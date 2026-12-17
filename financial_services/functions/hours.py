"""Opening hours and the local time, read from the variant.

Hours and timezone are variant attributes (`opening_hours`, `timezone`) so that
onboarding can write them per site. `opening_hours` has one line per day in the
form `Monday: 09:00-18:00` or `Sunday: closed`.

Onboarding leaves `opening_hours` blank when it can't check the hours. Blank or
unreadable hours (no day with an open time) mean: the rules treat the contact
centre as open, so no caller is ever told we're closed on a guess, and what the
agent says is that it doesn't have the hours in front of it, never a made-up time.
A day missing from a filled-in list is closed. A day can have split hours ("09:00-12:00; 13:00-18:00"), and a close at or before
the open runs past midnight ("00:00-00:00" is 24 hours); see day_ranges.

Out of hours, the call goes on as normal: only transfers change (functions/handoff.py).
"""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import company
from functions.clock import local_now

DEFAULT_TIMEZONE = "America/New_York"
# Dashes onboarding or a person may write between two times: hyphen, figure dash, en dash,
# em dash, horizontal bar, minus sign, hyphen bullet and small/fullwidth hyphen-minus.
_DASHES = re.compile(
    r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u2043\ufe58\ufe63\uff0d]"
)
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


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


def now(conv) -> datetime:
    return local_now(conv, timezone(conv))


def normalize_dashes(text) -> str:
    """Every dash variant as a plain hyphen, so "09:00–18:00" reads like "09:00-18:00"."""
    return _DASHES.sub("-", str(text or ""))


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


def parse_opening_hours(text) -> dict[int, list[tuple[int, int]]]:
    """{weekday: day_ranges}, with [] for a day listed as closed. A line can cover several days
    ("Mon-Fri: 09:00-17:00", see line_days). A day that isn't listed is left out, and is closed
    once any day has hours. {} (unknown) when any non-blank line can't be read."""
    out: dict[int, list[tuple[int, int]]] = {}
    for line in normalize_dashes(text).splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        days = line_days(key)
        if not sep or days is None or not readable_hours(value):
            return {}
        for day in days:
            out[day] = day_ranges(value)
    return out


def opening_table(conv) -> dict[int, list[tuple[int, int]]]:
    """The variant's hours, or {} when they're blank or unreadable (no day with an open time)."""
    table = parse_opening_hours(
        getattr(conv.variant, "opening_hours", "") if conv.variant else ""
    )
    return table if any(table.values()) else {}


def has_hours(conv) -> bool:
    return bool(opening_table(conv))


def is_open(conv, at: datetime | None = None) -> bool:
    table = opening_table(conv)
    if not table:
        return True  # blank or unreadable hours: never treat the caller as out of hours
    moment = at or now(conv)
    yesterday = table.get((moment.weekday() - 1) % 7, [])
    today = table.get(moment.weekday(), [])
    return open_at_minute(today, yesterday, moment.hour * 60 + moment.minute)


def next_open(conv, at: datetime | None = None) -> datetime | None:
    """When the contact centre next opens, from the listed days; None if no listed day opens."""
    table = opening_table(conv)
    moment = at or now(conv)
    for ahead in range(8):
        day = moment + timedelta(days=ahead)
        for start, _end in table.get(day.weekday(), []):
            opens = day.replace(
                hour=start // 60, minute=start % 60, second=0, microsecond=0
            )
            if opens > moment:
                return opens
    return None


def back_line(conv, at: datetime | None = None) -> str:
    """'They're back at 9 tomorrow morning.' for the closed-team line, or '' if unknown."""
    moment = at or now(conv)
    opens = next_open(conv, moment)
    if not opens:
        return ""
    clock = f"{opens.hour % 12 or 12}" + (
        f":{opens.minute:02d}" if opens.minute else ""
    )
    part = (
        "morning"
        if opens.hour < 12
        else ("afternoon" if opens.hour < 17 else "evening")
    )
    days = (opens.date() - moment.date()).days
    if days == 0:
        when = f"this {part}"
    elif days == 1:
        when = f"tomorrow {part}"
    else:
        when = f"on {opens.strftime('%A')} {part}"
    return f"They're back at {clock} {when}."


def is_out_of_hours(conv, at: datetime | None = None) -> bool:
    """Closed right now by the variant's opening hours. Blank or unreadable hours are open."""
    return not is_open(conv, at)


def date_guide(today) -> str:
    """Dates the model needs to turn "Friday" or "next week" into YYYY-MM-DD."""
    days = [today + timedelta(days=n) for n in range(1, 9)]
    listing = ", ".join(
        f"{d.strftime('%A %B')} {d.day} = {d.isoformat()}" for d in days
    )
    return f"Today is {today.isoformat()}. Next 8 days: {listing}."


def _say_minutes(minute: int) -> str:
    hour, minute = divmod(minute % DAY_MINUTES, 60)
    if (hour, minute) in ((12, 0), (0, 0)):
        return "noon" if hour else "midnight"
    suffix = "am" if hour < 12 else "pm"
    h = hour % 12 or 12
    return f"{h}{suffix}" if not minute else f"{h}:{minute:02d}{suffix}"


def _say_ranges(ranges: list[tuple[int, int]]) -> str:
    """'9am to 12pm and 1pm to 6pm', or '24 hours' for a day open all day."""
    if any(end - start >= DAY_MINUTES for start, end in ranges):
        return "24 hours"
    return " and ".join(
        f"{_say_minutes(start)} to {_say_minutes(end)}" for start, end in ranges
    )


def not_to_hand(conv) -> str:
    """What the agent says instead of hours it doesn't have."""
    website = company.attr(conv, "website_url")
    line = "I'm sorry, I don't have our opening hours in front of me"
    if website:
        return f"{line}, but you'll find them on our website, {website}."
    return f"{line}, {company.TEAM_OFFER}"


def say_hours(conv) -> str:
    """'Monday to Friday, 9am to 6pm; closed Saturday and Sunday' from the variant.

    With blank or unreadable hours, the "not to hand" sentence instead.
    """
    table = opening_table(conv)
    if not table:
        return not_to_hand(conv)
    groups: list[list] = []
    for i, day in enumerate(DAYS):
        slot = table.get(i, [])
        if groups and groups[-1][1] == slot:
            groups[-1][0].append(day)
        else:
            groups.append([[day], slot])
    parts = []
    for days, slot in groups:
        span = days[0] if len(days) == 1 else f"{days[0]} to {days[-1]}"
        if slot:
            parts.append(f"{span}, {_say_ranges(slot)}")
        else:
            parts.append(
                f"closed {span}"
                if len(days) == 1
                else f"closed {days[0]} to {days[-1]}"
            )
    return "; ".join(parts)


def hours_line(conv) -> str:
    """The full sentence the agent says about our phone hours."""
    if not has_hours(conv):
        return not_to_hand(conv)
    return f"Our phone lines are open {say_hours(conv)}."
