"""Opening hours, read from the `opening_hours` variant attribute.

The attribute holds one line per day, as the onboarding scrape writes it:

    Monday: 08:00-17:00
    Saturday: closed
    Thursday: 08:00-12:00; 13:00-18:00
    Friday: 18:00-02:00                  (a close at or before the open is past midnight)
    Sunday: 00:00-00:00                  (open all day)

Everything that depends on the hours (is the shop open now, which slots fit a
day, what to tell a caller who asks) is decided here.

Blank or unreadable hours mean "unknown", never "closed". The agent says it
doesn't have the hours to hand, the shop never counts as out of hours (a caller
is never refused a transfer on a guess), and only the slot calendar falls back
to DEFAULT_OPENING_HOURS, so the mock never offers a Sunday or a 3am slot. The
default is never spoken: it isn't the shop's hours.
"""

import re
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# Slots only, when the hours are unknown: weekdays 8am-5pm, the usual week for a repair
# shop. Never said to the caller.
DEFAULT_OPENING_HOURS = {day: [(8 * 60, 17 * 60)] for day in DAYS[:5]} | {
    "saturday": [],
    "sunday": [],
}


@func_description("[UTIL] Opening hours helpers, not callable directly")
def hours(conv: Conversation):
    return "Opening hours module."


def _minutes(hhmm: str) -> int:
    h, m = hhmm.strip().split(":")
    return int(h) * 60 + int(m)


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


def parse_opening_hours(text) -> dict[str, list[tuple[int, int]]]:
    """{'monday': day_ranges}; [] for a closed day. A line can cover several days
    ("Mon-Fri: 09:00-17:00", see line_days). Days not listed are left out: once any day has
    hours, they are closed (shifts_on). {} (unknown) when any non-blank line can't be read."""
    parsed: dict[str, list[tuple[int, int]]] = {}
    for line in str(text or "").splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        days = line_days(key)
        if not sep or days is None or not readable_hours(value):
            return {}
        for day in days:
            parsed[DAYS[day]] = day_ranges(value)
    return parsed


def opening_hours(conv) -> dict[str, list[tuple[int, int]]]:
    text = getattr(conv.variant, "opening_hours", "") if conv.variant else ""
    return parse_opening_hours(text)


def known(conv) -> bool:
    """True when at least one day has an open time. Blank or unreadable hours are unknown."""
    return any(opening_hours(conv).values())


def shifts_on(conv, day: date) -> list[tuple[int, int]] | None:
    """The day's shifts, [] when closed, None when the hours aren't known."""
    table = opening_hours(conv)
    if not any(table.values()):
        return None
    return table.get(DAYS[day.weekday()], [])


def slot_shifts(conv, day: date) -> list[tuple[int, int]]:
    """The shifts appointments can sit in: the set hours, or the unspoken default."""
    shifts = shifts_on(conv, day)
    if shifts is None:
        return DEFAULT_OPENING_HOURS[DAYS[day.weekday()]]
    return shifts


def fits(conv, day: date, hhmm: str, length_minutes: int) -> bool:
    """Does an appointment starting at hhmm and lasting length_minutes fit the day's hours?"""
    start = _minutes(hhmm)
    return any(
        o <= start and start + length_minutes <= c for o, c in slot_shifts(conv, day)
    )


def is_open_at(conv, moment: datetime) -> bool:
    """Open at this moment. Unknown hours count as open: never out of hours on a guess."""
    shifts = shifts_on(conv, moment.date())
    if shifts is None:
        return True
    yesterday = shifts_on(conv, moment.date() - timedelta(days=1)) or []
    return open_at_minute(shifts, yesterday, moment.hour * 60 + moment.minute)


def say_time(hhmm: str) -> str:
    minute = _minutes(hhmm) % (24 * 60)
    h, m = divmod(minute, 60)
    if (h, m) == (12, 0):
        return "noon"
    if (h, m) == (0, 0):
        return "midnight"
    suffix = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}{suffix}" if not m else f"{h12}:{m:02d}{suffix}"


def _say_minutes(minute: int) -> str:
    minute %= DAY_MINUTES
    return say_time(f"{minute // 60:02d}:{minute % 60:02d}")


def say_shifts(shifts: list[tuple[int, int]]) -> str:
    if not shifts:
        return "closed"
    if any(c - o >= DAY_MINUTES for o, c in shifts):
        return "open 24 hours"
    return " and ".join(f"{_say_minutes(o)} to {_say_minutes(c)}" for o, c in shifts)


def say_open_now(conv, moment: datetime) -> str:
    """Open or closed at this moment, from the set hours only. "" when unknown."""
    if not known(conv):
        return ""
    minute = moment.hour * 60 + moment.minute
    today, yesterday = moment.date(), moment.date() - timedelta(days=1)
    closes = [c for o, c in shifts_on(conv, today) or [] if o <= minute < c]
    if any(
        c - o >= DAY_MINUTES for o, c in shifts_on(conv, today) or [] if o <= minute < c
    ):
        return "We're open 24 hours today."
    closes += [
        c - DAY_MINUTES
        for _o, c in shifts_on(conv, yesterday) or []
        if minute < c - DAY_MINUTES
    ]
    if closes:
        return f"We're open now until {_say_minutes(max(closes))}."
    for offset in range(8):
        day = today + timedelta(days=offset)
        starts = [o for o, _c in shifts_on(conv, day) or [] if offset or o > minute]
        if starts:
            when = (
                ["today", "tomorrow"][offset]
                if offset < 2
                else f"on {day.strftime('%A')}"
            )
            return f"We're closed right now; we open again at {_say_minutes(min(starts))} {when}."
    return "We're closed right now."


def say_day(conv, day: date) -> str:
    shifts = shifts_on(conv, day)
    if shifts is None:
        return ""
    return f"{day.strftime('%A')}: {say_shifts(shifts)}"


def summary(conv) -> str:
    """The week in a sentence, grouping days with the same hours."""
    table = opening_hours(conv)
    if not any(table.values()):
        return ""
    groups: list[tuple[list[str], str]] = []
    for day in DAYS:
        said = say_shifts(table[day]) if day in table else "closed"
        if groups and groups[-1][1] == said:
            groups[-1][0].append(day)
        else:
            groups.append(([day], said))
    parts = []
    for days, said in groups:
        name = days[0].capitalize()
        if len(days) == 2:
            name += f" and {days[1].capitalize()}"
        elif len(days) > 2:
            name += f" to {days[-1].capitalize()}"
        parts.append(f"{name} {said}")
    return "; ".join(parts) + "."
