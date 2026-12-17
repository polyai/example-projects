"""Appointment rules, availability, readbacks and spoken lines, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- when the practice is open (the opening_hours variant attribute; blank hours are
  never spoken and never make the practice "closed");
- availability, from the values the model passes (ISO date_from/date_to, an HH:MM
  time, a period of morning/afternoon/evening/any and an earliest boolean; code never
  reads what the caller said): whether the requested time is free, else the free
  times nearest the request first, capped (a day, a range of days, or the earliest);
  the nearest time on the nearest day before and after a day with nothing; no
  same-day or past bookings unless policy_same_day_appointments allows them, closed
  days, holiday closures and the booking horizon (functions/policy.py);
- write proposals: full exact details and one question; caller_confirmed 'true' (the
  model's reading of the caller's answer) goes ahead once, so one yes can't make two writes;
- the lines the design holds in code (done lines, the caller-ID question and the
  ID&V lines).
"""

import calendar
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from typing import Any, cast

from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, idnv, policy

WEEKDAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]
# The rules (slots, out of hours) use this when the opening_hours attribute is
# blank or unreadable. It is never spoken, and blank hours never mean closed.
DEFAULT_OPENING_HOURS = (
    "Monday: 08:00-17:00\nTuesday: 08:00-17:00\nWednesday: 08:00-17:00\n"
    "Thursday: 08:00-17:00\nFriday: 08:00-17:00\nSaturday: closed\nSunday: closed"
)
HOURS_NOT_TO_HAND = "I'm sorry, I don't have our opening hours in front of me"
ADDRESS_NOT_TO_HAND = "I'm sorry, I don't have our address in front of me"
PHONE_NOT_TO_HAND = "I'm sorry, I don't have our phone number in front of me"
# The walk-ins line topics read: walk-in details come from the connected website only.
NO_WALK_IN_INFO = (
    "Answer only from what you know about walk-ins here; otherwise say we don't have walk-in "
    "details to hand. Never guess whether we take walk-ins."
)
NEAREST_DAYS = 7  # how far either side of a full day to look for the nearest free day
EARLIEST_DAYS = 2  # an "earliest" search returns the free times on this many days
OFFER_CAP = 5  # at most this many times returned, nearest the request first
OFFER_FIRST = 2  # the times to offer; the rest only if those don't fit

# --- Lines held in code -------------------------------------------------------

CALLER_ID_QUESTION = "Is the number you're calling from the one on your patient record?"
# idnv's strict miss (attempt 1 of 2) says this, in place of its "account" wording.
MISMATCH_LINE = (
    "I'm sorry, those details don't match what we have. Could you say the phone number on "
    "your record again for me, or is it under a different one?"
)
ANYTHING_ELSE = "Is there anything else I can help with?"


@func_description(
    "[UTIL] Appointment rules and readback helpers, not callable directly"
)
def appointments(conv: Conversation):
    return "Appointment helpers module."


# --- Opening hours ------------------------------------------------------------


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


def parse_day_ranges(text: str) -> dict[int, list[tuple[int, int]]]:
    """'Monday: 08:00-17:00' per line -> {0: [(480, 1020)], ..., 6: []}, as day_ranges.

    A line can cover several days ('Mon-Fri: 08:00-17:00', see line_days). A day that is
    missing or 'closed' is closed. Any non-blank line that can't be read makes every day
    closed, which the callers treat as unknown hours. Every hours text goes through here."""
    ranges: dict[int, list[tuple[int, int]]] = {day: [] for day in range(7)}
    for line in str(text or "").splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        days = line_days(key)
        if not sep or days is None or not readable_hours(value):
            return {day: [] for day in range(7)}
        for day in days:
            ranges[day] = day_ranges(value)
    return ranges


def _hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def parse_opening_hours(text: str) -> dict[int, tuple[str, str] | None]:
    """{0: ('08:00', '17:00'), ..., 6: None}: each day's first open and last close (a close
    past midnight is '24:00'), for the slot calendar. None for a closed day."""
    return {
        day: (_hhmm(r[0][0]), _hhmm(min(max(end for _s, end in r), DAY_MINUTES)))
        if r
        else None
        for day, r in parse_day_ranges(text).items()
    }


def _attr(conv, name: str) -> str:
    return str((getattr(conv.variant, name, "") or "") if conv.variant else "").strip()


def hours_known(conv) -> bool:
    """True when the opening_hours attribute gives at least one open day. When it
    doesn't, the rules use DEFAULT_OPENING_HOURS but nothing spoken may."""
    return any(parse_opening_hours(_attr(conv, "opening_hours")).values())


def opening_hours(conv) -> dict[int, tuple[str, str] | None]:
    text = _attr(conv, "opening_hours")
    hours = parse_opening_hours(text)
    if not any(hours.values()):
        if text:
            conv.log.warning(
                "opening_hours attribute unreadable; using the default hours"
            )
        hours = parse_opening_hours(DEFAULT_OPENING_HOURS)
    return hours


def opening_ranges(conv) -> dict[int, list[tuple[int, int]]]:
    """The day ranges the rules use: the attribute's, or DEFAULT_OPENING_HOURS when it has no
    day with an open time."""
    ranges = parse_day_ranges(_attr(conv, "opening_hours"))
    return ranges if any(ranges.values()) else parse_day_ranges(DEFAULT_OPENING_HOURS)


def open_weekdays(conv) -> set[int]:
    return {day for day, hours in opening_hours(conv).items() if hours}


def hours_for_day(conv, day: date) -> tuple[str, str] | None:
    return opening_hours(conv)[day.weekday()]


def is_open_at(conv, moment: datetime) -> bool:
    """Open at this moment: today's ranges, and yesterday's past midnight. Always True with
    blank hours: they never mean closed. Closed on the practice's holiday closures
    (policy_holiday_closures)."""
    if not hours_known(conv):
        return True
    if policy.is_holiday(conv, moment.date()):
        return False
    ranges = opening_ranges(conv)
    minute = moment.hour * 60 + moment.minute
    return open_at_minute(
        ranges[moment.weekday()], ranges[(moment.weekday() - 1) % 7], minute
    )


def spoken_website(conv) -> str:
    """'www.example-practice.com' -> 'example-practice dot com'."""
    site = re.sub(r"^https?://", "", _attr(conv, "website_url"), flags=re.IGNORECASE)
    site = re.sub(r"^www\.", "", site, flags=re.IGNORECASE).rstrip("/")
    return site.replace(".", " dot ")


def _with_website(conv, line: str, what: str) -> str:
    """The not-to-hand line, pointing to the website only when website_url is set."""
    site = spoken_website(conv)
    return f"{line}, but {what} on our website, {site}" if site else line


def say_address(conv) -> str:
    """The address as spoken: address_info, else the written address, else the not-to-hand
    line. Never a blank or a sample address."""
    spoken = _attr(conv, "address_info") or _attr(conv, "address")
    return spoken or _with_website(conv, ADDRESS_NOT_TO_HAND, "it's") + "."


def say_phone(conv) -> str:
    return (
        _attr(conv, "phone_number")
        or _with_website(conv, PHONE_NOT_TO_HAND, "it's") + "."
    )


def say_walk_ins(conv) -> str:
    return NO_WALK_IN_INFO


def feedback_line(conv) -> str:
    """The feedback topic's line: the website only when website_url is set."""
    site = spoken_website(conv)
    if site:
        return (
            f"Thanks for telling us. You can leave feedback on our website, {site}, or I can put "
            "you through to the team."
        )
    return "Thanks for telling us. I can put you through to the team, who'd like to hear it."


def capitalise(text: str) -> str:
    """'your provider has …' -> 'Your provider has …' (a blank providers list says 'your
    provider' at the start of a sentence)."""
    return text[:1].upper() + text[1:]


def hours_not_to_hand(conv) -> str:
    site = spoken_website(conv)
    return (
        f"{HOURS_NOT_TO_HAND}, but they're on our website, {site}"
        if site
        else HOURS_NOT_TO_HAND
    )


def _say_minutes(minute: int) -> str:
    minute %= DAY_MINUTES
    return "midnight" if minute == 0 else say_time(_hhmm(minute))


def say_ranges(ranges: list[tuple[int, int]]) -> str:
    """'8am to noon and 1pm to 5pm', or '24 hours' for a day open all day."""
    if any(end - start >= DAY_MINUTES for start, end in ranges):
        return "24 hours"
    return " and ".join(f"{_say_minutes(a)} to {_say_minutes(b)}" for a, b in ranges)


def say_opening_hours(conv) -> str:
    """'Monday to Friday, 8am to 5pm, and closed at the weekend'. With the
    attribute blank or unreadable: the not-to-hand line. Never the default hours."""
    if not hours_known(conv):
        return hours_not_to_hand(conv)
    hours = opening_ranges(conv)
    groups: list[list] = []
    for day in range(7):
        if groups and groups[-1][1] == hours[day]:
            groups[-1][0].append(day)
        else:
            groups.append([[day], hours[day]])
    parts = []
    for days, ranges in groups:
        if days == [5, 6] and not ranges:
            parts.append("closed at the weekend")
            continue
        names = WEEKDAYS[days[0]]
        if len(days) == 2:
            names = f"{WEEKDAYS[days[0]]} and {WEEKDAYS[days[1]]}"
        elif len(days) > 2:
            names = f"{WEEKDAYS[days[0]]} to {WEEKDAYS[days[-1]]}"
        parts.append(f"{names}, {say_ranges(ranges)}" if ranges else f"closed {names}")
    return ", and ".join(parts) if len(parts) == 2 else "; ".join(parts)


def say_hours_today(conv, now: datetime) -> str:
    """Today's hours as a sentence, for the hours topic."""
    if not hours_known(conv):
        return hours_not_to_hand(conv) + "."
    ranges = opening_ranges(conv)[now.weekday()]
    if not ranges:
        when, opens = next_open(conv, now)
        return f"We're closed today. We're open again {when} from {say_time(opens)}."
    if say_ranges(ranges) == "24 hours":
        return "Today we're open 24 hours."
    spans = " and ".join(
        f"from {_say_minutes(a)} to {_say_minutes(b)}" for a, b in ranges
    )
    return f"Today we're open {spans}."


def say_open_now(conv, now: datetime) -> str:
    if not hours_known(conv):
        return hours_not_to_hand(conv) + "."
    if is_open_at(conv, now):
        ranges = opening_ranges(conv)
        minute = now.hour * 60 + now.minute
        today_ = [(a, b) for a, b in ranges[now.weekday()] if a <= minute < b]
        if any(b - a >= DAY_MINUTES for a, b in today_):
            return "We're open now, 24 hours today."
        closes = [b for _a, b in today_] + [
            b - DAY_MINUTES
            for _a, b in ranges[(now.weekday() - 1) % 7]
            if minute < b - DAY_MINUTES
        ]
        if closes:
            close = max(closes)
            when = (
                "tonight"
                if close == DAY_MINUTES
                else "tomorrow"
                if close > DAY_MINUTES
                else "today"
            )
            return f"We're open now, until {_say_minutes(close)} {when}."
        return "We're open now."
    when, opens = next_open(conv, now)
    return f"We're closed right now. We're open again {when} from {say_time(opens)}."


def next_open(conv, now: datetime) -> tuple[str, str]:
    """When we next open: ('today', '08:00'), ('tomorrow', '08:00') or ('on Monday', '08:00')."""
    hours = opening_ranges(conv)
    minute = now.hour * 60 + now.minute
    for offset in range(15):
        day = now.date() + timedelta(days=offset)
        starts = [a for a, _b in hours[day.weekday()] if offset or a > minute]
        if starts and not policy.is_holiday(conv, day):
            when = (
                "today"
                if offset == 0
                else "tomorrow"
                if offset == 1
                else f"on {WEEKDAYS[day.weekday()]}"
            )
            return when, _hhmm(min(starts))
    return "tomorrow", "08:00"


# --- Speaking dates and times ----------------------------------------------


def _ordinal(n: int) -> str:
    suffix = (
        "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"{n}{suffix}"


def say_date(iso: str, today_: date) -> str:
    """'today', 'tomorrow, Tuesday the 3rd', 'Thursday the 5th' within two weeks,
    then 'Monday, December 14th'. Never the year."""
    day = date.fromisoformat(iso)
    weekday = day.strftime("%A")
    if day == today_:
        return "today"
    if day == today_ + timedelta(days=1):
        return f"tomorrow, {weekday} the {_ordinal(day.day)}"
    if day - today_ <= timedelta(days=14):
        return f"{weekday} the {_ordinal(day.day)}"
    return f"{weekday}, {day.strftime('%B')} {_ordinal(day.day)}"


def short_date(iso: str, today_: date) -> str:
    """The date after its first mention: 'tomorrow', 'Thursday the 5th'."""
    day = date.fromisoformat(iso)
    if day == today_ + timedelta(days=1):
        return "tomorrow"
    return say_date(iso, today_)


def on_date(iso: str, today_: date) -> str:
    """'tomorrow' or 'on Thursday the 5th', for done lines and readbacks."""
    said = short_date(iso, today_)
    return said if said in ("today", "tomorrow") else f"on {said}"


def say_time(hhmm: str) -> str:
    hour, minute = (int(x) for x in hhmm.split(":"))
    if hour == 12 and minute == 0:
        return "noon"
    suffix = "am" if hour < 12 else "pm"
    hour12 = hour % 12 or 12
    return f"{hour12}{suffix}" if not minute else f"{hour12}:{minute:02d}{suffix}"


def today(conv) -> date:
    """The call's local date (start_function stores it as today_iso)."""
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (TypeError, ValueError):
        from functions.start_function import local_now

        return local_now(conv)[1].date()


# --- Appointment types --------------------------------------------------------


def _letters(value: str) -> str:
    return re.sub(r"[^a-z]", "", (value or "").lower())


def normalise_type(value: str, conv=None) -> str:
    """The appointment type as one of the practice's types (policy_appointment_types;
    'toothache visit' -> 'Toothache visit', 'treatment visit' -> 'Treatment visit'), or '' when it isn't one of
    them. A format check only: the model picks the type from what the caller said.
    No types set (blank): any type is booked, as the caller said it."""
    key = _letters(value)
    types = (
        policy.appointment_types(conv)
        if conv is not None
        else api_client.APPOINTMENT_TYPES
    )
    if not types:
        said = re.sub(r"\s+", " ", str(value or "")).strip()[:60]
        return said[:1].upper() + said[1:] if key else ""
    return next((t for t in types if key and _letters(t) == key), "")


def kind(appt_type: str) -> str:
    return (appt_type or "appointment").lower()


# --- Availability -------------------------------------------------------------


def slot_key(slot: dict) -> str:
    return f"{slot['date']} {slot['start']}"


def parse_slot(value: str) -> tuple[str, str] | None:
    """'2026-11-05 15:30' (or with a T) -> ('2026-11-05', '15:30'); None if not that shape."""
    match = re.match(r"^\s*(\d{4}-\d{2}-\d{2})[ T]+(\d{1,2}):(\d{2})", str(value or ""))
    if not match:
        return None
    try:
        day = date.fromisoformat(match.group(1))
    except ValueError:
        return None
    hour, minute = int(match.group(2)), int(match.group(3))
    if hour > 23 or minute > 59:
        return None
    return day.isoformat(), f"{hour:02d}:{minute:02d}"


def _parse_time(value: str) -> str | None:
    """'14:00' -> '14:00'; '' -> ''; anything else -> None."""
    text = str(value or "").strip()
    if not text:
        return ""
    match = re.match(r"^(\d{1,2}):(\d{2})$", text)
    if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        return None
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def _iso(value) -> date | None:
    """The model's YYYY-MM-DD as a date; None if it isn't exactly that."""
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def is_true(value) -> bool:
    """A boolean parameter the model set: True or 'true'."""
    return value is True or str(value).strip().lower() == "true"


PERIODS = ("morning", "afternoon", "evening", "any")
_PERIOD_BOUNDS = {
    "morning": ("00:00", "12:00"),
    "afternoon": ("12:00", "17:00"),
    "evening": ("17:00", "24:00"),
}
NOT_A_DATE = (
    "NOT CHECKED: dates must be YYYY-MM-DD. Work the date out from the date guide; if what the "
    "caller said could be more than one day, ask them which, then call again."
)
NOT_A_TIME = (
    "NOT CHECKED: pass preferred_time as HH:MM in 24-hour time (2pm is 14:00), or empty for any "
    "time. If the caller didn't say am or pm and it isn't clear, ask them. Then call again."
)
NOT_A_PERIOD = (
    "NOT CHECKED: period must be exactly morning, afternoon, evening or any (any when the caller "
    "gave no part of the day). If the part of the day they want isn't clear, ask them. Then call "
    "again."
)
PERIOD_CLASH = (
    "NOT CHECKED: the time and the part of the day don't fit together. Ask the caller which they "
    "meant, then call again."
)


def _in_period(hhmm, period):
    lower, upper = _PERIOD_BOUNDS[period]
    return lower <= hhmm < upper


def _period_slots(slots, period):
    return [s for s in slots if not period or _in_period(s["start"], period)]


def search_criteria(
    conv, date_from, date_to, preferred_time, period, earliest
) -> dict | str:
    """The model's search values checked for format only: {"first", "last", "time",
    "period", "earliest"} or an instruction saying what to pass instead.

    The model works out the dates from what the caller said (the date guide) and passes
    them as YYYY-MM-DD; code never reads the caller's words."""
    wanted_period = str(period or "").strip().lower() or "any"
    if wanted_period not in PERIODS:
        return NOT_A_PERIOD
    wanted_time = _parse_time(preferred_time)
    if wanted_time is None:
        return NOT_A_TIME
    if (
        wanted_period != "any"
        and wanted_time
        and not _in_period(wanted_time, wanted_period)
    ):
        return PERIOD_CLASH
    days = []
    for value in (date_from, date_to):
        if not str(value or "").strip():
            days.append(None)
            continue
        day = _iso(value)
        if day is None:
            return NOT_A_DATE
        if day < today(conv):
            return (
                f"NOT CHECKED: {day.isoformat()} has already passed. Ask the caller which day "
                "they mean, then call again."
            )
        days.append(day)
    first, last = days
    if first and last and last < first:
        return "NOT CHECKED: date_to is before date_from. Check the dates, then call again."
    if last and not first and not is_true(earliest):
        return (
            "NOT CHECKED: pass date_from as well as date_to (the same day for one day)."
        )
    return {
        "first": first,
        "last": last,
        "time": wanted_time,
        "period": "" if wanted_period == "any" else wanted_period,
        "earliest": is_true(earliest),
    }


def _times(slots: list[dict]) -> str:
    return ", ".join(f"{say_time(s['start'])} [{slot_key(s)}]" for s in slots)


def _offer_and_others(slots: list[dict]) -> str:
    """'Offer: 10:30am [..], 2pm [..]. Only if those two don't fit …: 3:30pm [..].'"""
    text = f"Offer: {_times(slots[:OFFER_FIRST])}."
    if slots[OFFER_FIRST:]:
        text += (
            " Only if those two don't fit what they said or they ask for others: "
            f"{_times(slots[OFFER_FIRST:])}."
        )
    return text


def _dated_times(slots: list[dict], today_: date) -> str:
    """'tomorrow 10:30am [2026-10-22 10:30], Monday the 26th 9am [2026-10-26 09:00]'."""
    return (
        ", ".join(
            f"{short_date(s['date'], today_)} {say_time(s['start'])} [{slot_key(s)}]"
            for s in slots
        )
        or "none"
    )


def open_slots(conv, start: date, provider_id: str, days: int) -> list[dict]:
    """The practice system's free times, minus holiday closures and, today, times already gone."""
    slots = api_client.open_slots(conv, start, provider_id, days=days)
    today_ = today(conv)
    now = ""
    if any(s["date"] == today_.isoformat() for s in slots):
        from functions.start_function import local_now

        now = local_now(conv)[1].strftime("%H:%M")
    return [
        s
        for s in slots
        if not policy.is_holiday(conv, date.fromisoformat(s["date"]))
        and not (s["date"] == today_.isoformat() and s["start"] <= now)
    ]


def first_bookable_day(conv) -> date:
    """Today when same-day appointments are booked by phone, else tomorrow."""
    return today(conv) + timedelta(days=0 if policy.same_day_by_phone(conv) else 1)


def _day_slots(conv, provider_id: str, day: date) -> list[dict]:
    return open_slots(conv, day, provider_id, days=1)


def _nearest(conv, provider_id: str, day: date, step: int) -> list[dict]:
    """The free times on the nearest day before (step -1) or after (step 1), within
    NEAREST_DAYS, never today or earlier."""
    for offset in range(1, NEAREST_DAYS + 1):
        other = day + timedelta(days=offset * step)
        if other < first_bookable_day(conv):
            return []
        slots = _day_slots(conv, provider_id, other)
        if slots:
            return slots
    return []


def _closest(slots: list[dict], day: date, hhmm: str) -> list[dict]:
    """The slots nearest a day and time first, at most OFFER_CAP. Reshaping, not filtering:
    the model picks from these to fit what the caller said."""
    target = datetime.combine(day, datetime.strptime(hhmm or "00:00", "%H:%M").time())

    def distance(slot):
        moment = datetime.fromisoformat(f"{slot['date']}T{slot['start']}")
        return abs((moment - target).total_seconds()), moment

    return sorted(slots, key=distance)[:OFFER_CAP]


def availability(conv, provider_id: str, criteria: dict, handoff_reason: str) -> dict:
    """Read-only candidate search from the model's checked criteria (search_criteria).

    Three shapes: the earliest (optionally between date_from and date_to), one day, or
    every day from date_from to date_to. Criteria are not consent: this never creates
    an offer, readback or appointment proposal."""
    out: dict[str, Any] = {"text": "", "slots": [], "offer": None}
    first_day = first_bookable_day(conv)
    horizon = policy.booking_horizon_days(conv)
    ahead = policy.say_days(horizon)
    last_day = today(conv) + timedelta(days=horizon)
    period, wanted_time = criteria["period"], criteria["time"]
    doctor = api_client.providers(conv)[api_client._provider_id(conv, provider_id)]

    def bookable(slots, lower, upper):
        return sorted(
            [
                slot
                for slot in _period_slots(slots, period)
                if lower.isoformat() <= slot["date"] <= upper.isoformat()
                and (not wanted_time or slot["start"] == wanted_time)
                and (
                    not hours_known(conv)
                    or hours_for_day(conv, date.fromisoformat(slot["date"]))
                )
            ],
            key=lambda slot: (slot["date"], slot["start"]),
        )

    if criteria["earliest"]:
        lower = max(first_day, criteria["first"] or first_day)
        upper = min(last_day, criteria["last"] or last_day)
        bounded = bool(criteria["first"] or criteria["last"])
        query_days = (upper - lower).days + 1 if bounded else horizon
        slots = (
            bookable(
                open_slots(conv, lower, provider_id, days=query_days), lower, upper
            )
            if lower <= upper
            else []
        )
        if not slots and bounded:
            out["text"] = (
                f"NO MATCHING TIMES: no bookable {period or 'any-time'} times from "
                f"{lower.isoformat()} through {upper.isoformat()}. Keep the caller's conditions; "
                "ask which date or time they'd like to change. No appointment has been selected "
                "or authorized."
            )
            return out
        if not slots and (period or wanted_time):
            out["text"] = (
                f"NO MATCHING TIMES: no {period or say_time(wanted_time)} times were found in the "
                "booking window. Ask whether another time or day would work; no time has been "
                "offered or booked."
            )
            return out
        if not slots:
            out["text"] = (
                f"NOTHING FREE with {doctor} in the next {ahead}. Say: \"I'm sorry, I can't "
                f"see anything free with {doctor} in the next {ahead}. Our scheduling team "
                f'may be able to help. Shall I put you through?" If they agree, hand the call off'
                "."
            )
            return out
        days = sorted({s["date"] for s in slots})[:EARLIEST_DAYS]
        first = slots[0]
        others = [s for s in slots[1:] if s["date"] in days][: OFFER_CAP - OFFER_FIRST]
        label = f"EARLIEST{' ' + period.upper() if period else ''} CANDIDATE"
        first_text = (
            f"{label}: {say_date(first['date'], today(conv))}, at {say_time(first['start'])} "
            f"with {doctor} [{slot_key(first)}]. "
        )
        out.update(
            slots=[first, *others],
            candidate_kind="earliest",
            first_candidate_text=first_text,
        )
        out["text"] = (
            f"{first_text}Other candidates: {_dated_times(others, today(conv))}. "
            "No appointment has been selected or authorized. Ask which candidate they want."
        )
        return out

    start, end = criteria["first"], criteria["last"] or criteria["first"]
    if end != start:
        # A range never uses nearest-day fallbacks: it's intersected with the booking
        # window and every free time in it is a candidate, earliest first.
        lower, upper = max(start, first_day), min(end, last_day)
        slots = (
            bookable(
                open_slots(conv, lower, provider_id, days=(upper - lower).days + 1),
                lower,
                upper,
            )
            if lower <= upper
            else []
        )[:OFFER_CAP]
        out["slots"] = slots
        timing = (
            f"at {say_time(wanted_time)}" if wanted_time else (period or "any time")
        )
        if not slots:
            out["text"] = (
                f"NO MATCHING TIMES: no bookable times {timing} from {say_date(start.isoformat(), today(conv))} "
                f"through {say_date(end.isoformat(), today(conv))}. Say so with those dates, keep "
                "the caller's conditions and ask whether another week or day would suit; do not "
                "substitute one yourself."
            )
        else:
            out["text"] = (
                f"CANDIDATES FROM {start.isoformat()} THROUGH {end.isoformat()} ({timing}): "
                f"{_dated_times(slots, today(conv))} with {doctor}. Say the dates as you offer "
                "them, keep the caller's conditions, and ask which candidate fits. No appointment "
                "has been selected or changed."
            )
        return out

    wanted = start
    if wanted == today(conv) and not policy.same_day_by_phone(conv):
        earliest = _period_slots(
            open_slots(conv, first_day, provider_id, days=horizon), period
        )[:1]
        out.update(slots=earliest)
        line = (
            "SAME DAY: we can't book same-day appointments over the phone. Say: \"We can't book "
            "same-day appointments over the phone, I'm afraid.\""
        )
        if earliest:
            e = earliest[0]
            line += (
                f" The earliest from tomorrow is {say_date(e['date'], today(conv))} at "
                f"{say_time(e['start'])} with {doctor} [{slot_key(e)}]."
            )
        if earliest or not period:
            line += " Offer that earliest time."
        else:
            line += " Ask whether another day or period would work."
        out["text"] = line
        return out
    if wanted > last_day:
        out["text"] = (
            f"TOO FAR AHEAD: appointments can be booked up to {ahead} ahead by phone. Say so, "
            f"and ask for a day in the next {ahead}, or offer the earliest."
        )
        return out
    if policy.is_holiday(conv, wanted):
        conv.write_metric("CLOSED_DAY_REQUESTED", "holiday")
        spoken = say_date(wanted.isoformat(), today(conv))
        out["text"] = (
            f"CLOSED: we're closed {'' if spoken.startswith('tomorrow') else 'on '}{spoken} for a "
            f"holiday. Say: \"We're closed that day for the holiday, I'm afraid. Would another "
            'day work for you?"'
        )
        return out
    if hours_known(conv) and not hours_for_day(conv, wanted):
        name = WEEKDAYS[wanted.weekday()]
        conv.write_metric("CLOSED_DAY_REQUESTED", name)
        out["text"] = (
            f"CLOSED: we're closed on {name}s. Say: \"We're closed on {name}s, I'm afraid. "
            'Would another day work for you?"'
        )
        return out

    spoken = say_date(wanted.isoformat(), today(conv))
    on_day = spoken if spoken.startswith("tomorrow") else f"on {spoken}"
    slots = _period_slots(_day_slots(conv, provider_id, wanted), period)
    if period and not slots:
        out["text"] = (
            f"NO MATCHING TIMES: no {period} times were found {on_day} with {doctor}. Ask "
            "whether another period or day would work; do not silently substitute another period."
        )
        return out
    if wanted_time:
        free = next((s for s in slots if s["start"] == wanted_time), None)
        if free:
            out.update(slots=[free])
            out["text"] = (
                f"FREE: {doctor} has {say_time(wanted_time)} free {on_day} "
                f"[{slot_key(free)}]. Candidate only; no appointment selected or authorized."
            )
            return out
        if slots:
            nearest = _closest(slots, wanted, wanted_time)
            out.update(slots=nearest)
            out["text"] = (
                f"NOT FREE: {doctor} is fully booked at {say_time(wanted_time)} {on_day}. "
                f'{_offer_and_others(nearest)} Say so, offer those, and ask "Would either of '
                'those work?"'
            )
            return out
    elif slots:
        shown = slots[:OFFER_CAP]
        out.update(slots=shown)
        out["text"] = (
            f"FREE ON {spoken}{' ' + period if period else ''} with {doctor}. "
            f'{_offer_and_others(shown)} Offer those and ask "Would either of those work?"'
        )
        return out

    before = _nearest(conv, provider_id, wanted, -1)[-1:]
    after = _nearest(conv, provider_id, wanted, 1)[:1]
    out.update(slots=before + after)
    if not before + after:
        out["text"] = (
            f"FULLY BOOKED: {doctor} has nothing free {on_day}, or in the week either "
            "side. Say so, and ask if another day would work, or offer the earliest."
        )
        return out
    out["text"] = (
        f"FULLY BOOKED: {doctor} has nothing free {on_day}. Nearest: "
        f"{_dated_times(before + after, today(conv))}. Say {doctor}'s fully booked on "
        f"{WEEKDAYS[wanted.weekday()]}, offer "
        + ("these" if len(before + after) > 1 else "this")
        + ", and ask "
        + (
            '"Would either of those work?"'
            if len(before + after) > 1
            else '"Would that work?"'
        )
    )
    return out


def slot_is_free(conv, provider_id: str, day: str, start: str) -> bool:
    slots = _day_slots(conv, provider_id, date.fromisoformat(day))
    return any(s["start"] == start for s in slots)


# --- Write consent ------------------------------------------------------------
# Search criteria and write authority are separate. A search is never consent, and each
# search drops any pending proposal. A write goes ahead only when:
# - the tool has given the exact read-back (full date, time, provider);
# - the model passes caller_confirmed true, which the step prompt allows only after a clear
#   yes to that read-back (code never reads the transcript or counts caller turns);
# - the patient, appointment, slot and search are the same as when it was proposed.
# The read-back is used once, even when the write then fails.


def _digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def patient_frame(conv):
    """Identity/provider changes invalidate an earlier patient's candidates."""
    patient = idnv.customer(conv) or {}
    return {"id": patient.get("id"), "record": _digest(patient)}


def invalidate_proposal(conv):
    conv.state.appointment_proposal = None
    if conv.state.last_said_key == "appointment-proposal":
        conv.state.last_said = ""
        conv.state.last_said_key = ""
    for key in ("booking", "move", "cancel"):
        forget_readback(conv, key)


def begin_search(conv, task, criteria):
    """Invalidate authority before any lookup, including failed/corrected queries."""
    invalidate_proposal(conv)
    generation = conv.state.appointment_search_generation
    generation = generation + 1 if type(generation) is int else 1
    conv.state.appointment_search_generation = generation
    return {
        "generation": generation,
        "task": task,
        "patient": patient_frame(conv),
        "criteria": dict(criteria),
    }


def search_is_current(conv, search, task):
    return (
        isinstance(search, dict)
        and search.get("task") == task
        and search.get("patient") == patient_frame(conv)
        and search.get("generation") == conv.state.appointment_search_generation
    )


def proposal_line(conv, action, slot, appt_type, original=None):
    """Full calendar date and provider; no identity answers."""
    day = date.fromisoformat(slot["date"])
    when = f"{WEEKDAYS[day.weekday()]}, {calendar.month_name[day.month]} {day.day}, {day.year}"
    description = f"your {kind(appt_type)} with {slot['provider']} on {when} at {say_time(slot['start'])}"
    if action == "move":
        before = proposal_line(conv, "cancel", original, cast(dict, original)["type"])
        # Use the same full old appointment description without a cancel question.
        old = before.removeprefix("Shall I go ahead and cancel ").removesuffix(
            " now, without waiting for anything else?"
        )
        return for_patient(
            conv,
            f"Shall I go ahead and move {old} to {description} now, without waiting for anything else?",
        )
    return for_patient(
        conv,
        f"Shall I go ahead and {action} {description} now, without waiting for anything else?",
    )


def _issue_proposal(conv, frame, line):
    say_line(conv, line, "appointment-proposal")
    conv.state.appointment_proposal = {
        "frame": json.loads(json.dumps(frame)),
        "line": line,
    }
    return {
        "content": f'NOT DONE: nothing has changed yet. Ask "{line}" word for word, as the last thing you say, then wait for their answer. Only a clear yes confirms it: then call the same appointment tool again with caller_confirmed true. If they say no, call it with caller_confirmed no. Send every other reply to it with caller_confirmed false. Never pass true before the caller has confirmed this read-back.',
    }


def repeat_appointment_question(conv):
    """Repeat the exact proposal."""
    pending = conv.state.appointment_proposal
    if not isinstance(pending, dict):
        return None
    if not idnv.is_verified(conv, idnv.LAX) or pending.get("frame", {}).get(
        "patient"
    ) != patient_frame(conv):
        invalidate_proposal(conv)
        return {
            "content": 'NOT REPEATED: no appointment details can be repeated from an earlier identity. Say: "Before I repeat any appointment details, we need to confirm which patient this is for." Then verify the caller and prepare a new proposal.',
        }
    return _issue_proposal(conv, pending["frame"], pending["line"])


def mutation_confirmation(conv, action, frame, line, caller_confirmed):
    """None permits one exact write attempt; anything else is what to do instead.

    The first call gives the read-back. A call with caller_confirmed true and the frame
    unchanged lets the write go ahead once: the write uses the read-back up, so one yes
    can't make two writes. A changed frame gets a new read-back. Only caller_confirmed
    'no' withdraws it; anything else (a repeated call, or one before the caller answered)
    gets the same question again."""
    frame = {**frame, "proposal_line": line}
    pending = conv.state.appointment_proposal
    if not isinstance(pending, dict) or pending.get("frame") != frame:
        return _issue_proposal(conv, frame, line)
    answer = str(caller_confirmed or "").strip().lower()
    if answer not in ("true", "no"):
        # No answer yet (a repeated call, or one before the caller replied): the same
        # question again, and the read-back stays for the caller's answer.
        return _issue_proposal(conv, frame, line)
    # Used up before the API boundary, including a failed API attempt.
    invalidate_proposal(conv)
    if answer == "true":
        return None
    return {
        "content": "NOT DONE: the caller didn't agree to this exact change. No appointment changed. Say: \"I haven't changed any appointment. We can leave it there, or discuss what still needs checking.\" Then wait for their answer. Keep any conditions they gave in force.",
    }


# --- Readbacks --------------------------------------------------------------


def _readbacks(conv) -> dict:
    return dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}


def readback(conv, key: str) -> dict | None:
    """What was last read back for `key`: {"item": ..., "fields": {...}}."""
    return _readbacks(conv).get(key)


def mark_readback(conv, key: str, item: str, fields: dict, offer: bool = False) -> dict:
    """Record what the caller is hearing for `key`.
    Returns the fields that changed since the last readback: all of them the first
    time, or after an offer (an offer the caller turned down isn't a readback to
    correct). `offer` marks an offer that named everything and asked to go ahead."""
    store = _readbacks(conv)
    last = store.get(key) or {}
    before = {} if last.get("offer") else (last.get("fields") or {})
    changed = (
        {k: v for k, v in fields.items() if before.get(k) != v}
        if before
        else dict(fields)
    )
    store[key] = {
        "item": item,
        "fields": dict(fields),
        "offer": offer,
    }
    conv.state.readbacks = store
    return changed


def readback_is_current(conv, key: str, item: str) -> bool:
    return (readback(conv, key) or {}).get("item") == item


def forget_readback(conv, key: str) -> None:
    store = _readbacks(conv)
    store.pop(key, None)
    conv.state.readbacks = store


def readback_fields(
    slot: dict, appt_type: str, today_: date, doctor: bool = True
) -> dict:
    fields = {"type": kind(appt_type)}
    if doctor:
        fields["doctor"] = slot["provider"]
    fields["day"] = short_date(slot["date"], today_)
    fields["time"] = say_time(slot["start"])
    return fields


def read_back_text(fields: dict, changed: dict) -> str:
    """The fields to read back: all of them, or only those that changed."""
    labels = {
        "type": "the type",
        "doctor": "the dentist",
        "day": "the day",
        "time": "the time",
    }
    use = changed if changed and changed != fields else fields
    listing = ", ".join(f"{labels[k]} {v}" for k, v in use.items())
    if use is fields:
        return f"read back, in one sentence, {listing}"
    return f"read back only what changed, {listing}"


# --- Upcoming appointments ----------------------------------------------------


def describe(appt: dict, conv, doctor: bool = True) -> str:
    """'a treatment visit with Dr. Smith on Thursday the 5th at 10am'."""
    who = f" with {appt['provider']}" if doctor else ""
    return (
        f"a {kind(appt.get('type'))}{who} {on_date(appt['date'], today(conv))} at "
        f"{say_time(appt['start'])}"
    )


def upcoming(conv) -> list[dict]:
    patient = idnv.customer(conv)
    if not patient:
        return []
    return api_client.list_appointments(conv, patient["id"])


def selected(conv) -> dict | None:
    wanted = conv.state.selected_appointment_id
    return next((a for a in upcoming(conv) if a["id"] == wanted), None)


def select_for_task(conv, task: str) -> str:
    """Pick the appointment a check / move / cancel is about and say what to do.

    One: it is selected. Two: both are named and the caller is asked which.
    Three or more: the soonest, and how many others. None: a new booking is offered.
    """
    conv.state.selected_appointment_id = ""
    appts = upcoming(conv)
    if not appts:
        conv.write_metric("NO_UPCOMING_APPOINTMENT", task)
        return (
            "NO UPCOMING APPOINTMENTS on this record. Say: \"I can't see any upcoming "
            'appointments for you. Would you like to book one?" If they do, call '
            "start_booking_flow."
        )
    if len(appts) == 1:
        conv.state.selected_appointment_id = appts[0]["id"]
        return f"APPOINTMENT: {describe(appts[0], conv)}."
    if len(appts) == 2:
        a, b = appts
        return (
            f'TWO APPOINTMENTS: {describe(a, conv)}; {describe(b, conv)}. Say "I can see two '
            f"appointments: a {kind(a['type'])} {on_date(a['date'], today(conv))} and a "
            f'{kind(b["type"])} {on_date(b["date"], today(conv))}. Which one is it about?" '
            "Then call choose_appointment with the one they mean."
        )
    first = appts[0]
    return (
        f'{len(appts)} APPOINTMENTS. Soonest: {describe(first, conv)}. Say "Your next one is a '
        f"{kind(first['type'])} {on_date(first['date'], today(conv))}, and you've got "
        f'{len(appts) - 1} more after that. Is it that one?" Then call choose_appointment '
        "with the one they mean."
    )


def choose(conv, appointment_date: str, appointment_type: str) -> dict | None:
    text = str(appointment_date or "").strip()
    try:
        wanted = date.fromisoformat(text[:10]) if text else None
    except ValueError:
        wanted = None
    want_kind = normalise_type(appointment_type, conv)
    matches = [
        a
        for a in upcoming(conv)
        if (not wanted or a["date"] == wanted.isoformat())
        and (not want_kind or a["type"] == want_kind)
    ]
    if len(matches) == 1 and (wanted or want_kind):
        conv.state.selected_appointment_id = matches[0]["id"]
        return matches[0]
    return None


# --- The cancel readback (entry step and choose_appointment) ------------------


def cancel_fields(conv, appt: dict) -> dict:
    return readback_fields(appt, appt.get("type"), today(conv))


def minutes_until(conv, appt: dict) -> float:
    """Minutes from now (the practice's time) to the appointment's start."""
    from functions.start_function import local_now

    now = local_now(conv)[1]
    start = datetime.fromisoformat(f"{appt['date']}T{appt['start']}").replace(
        tzinfo=now.tzinfo
    )
    return (start - now).total_seconds() / 60


def late_notice(conv, appt: dict) -> str:
    """The late-cancellation fee line when the appointment is inside the notice window."""
    try:
        return policy.late_notice_line(conv, minutes_until(conv, appt))
    except Exception:
        conv.log.warning("late notice check failed", exc_info=True)
        return ""


def policy_if_asked(conv) -> str:
    return (
        " Any fee in this readback is for this appointment only; it doesn't tell you the policy "
        "or fee for other types of appointment. If they ask about the cancellation policy, answer "
        "only from what you know; if you don't have it, say so."
    )


def cancel_confirmation(conv, appt, caller_confirmed, reason):
    frame = {
        "action": "cancel",
        "patient": patient_frame(conv),
        "original": dict(appt),
        "reason": str(reason or "").strip(),
    }
    line = proposal_line(conv, "cancel", appt, appt["type"])
    late = late_notice(conv, appt)
    result = mutation_confirmation(
        conv,
        "cancel",
        frame,
        (late + " " if late else "") + line,
        caller_confirmed,
    )
    if isinstance(result, dict):
        result["content"] += policy_if_asked(conv)
    return result


def cancel_readback(conv):
    if not idnv.is_verified(conv, idnv.LAX):
        return gate(conv, "cancel_appointment")
    appt = selected(conv)
    if not appt:
        return "First find out which appointment they want to cancel."
    return cancel_confirmation(conv, appt, "", "")


# --- Verification wording -------------------------------------------------------


def idnv_wording(text: str) -> str:
    """idnv's shared returns in this template's words: a patient record, not an account."""
    text = str(text or "").replace(idnv.MISMATCH_LINE, MISMATCH_LINE)
    for old, new in (
        (
            "Could you say the full number again for me?",
            "Could you say the number again for me?",
        ),
        ("on their account", "on their patient record"),
        ("on your account", "on your patient record"),
        (
            "whether there's an account on the number",
            "whether there's a record on the number",
        ),
    ):
        text = text.replace(old, new)
    return text


def gate(conv, resume: str):
    """Strict ID&V gate for a task: None when verified, else the instruction to verify. A task
    switched off in real-time config (functions/connector_flows.py) transfers first."""
    off = connector_flows.switched_off(conv, resume)
    if off:
        return off
    said = idnv.require(
        conv, resume, strength=idnv.LAX, caller_id_question=CALLER_ID_QUESTION
    )
    if not said:
        return None
    return (
        'Start with "Of course, I can help with that. First I just need to confirm a few '
        'details." If they\'re calling for someone else, ask about the patient ("her patient '
        'record"). ' + idnv_wording(said)
    )


# --- What was last said, for repeat_last ----------------------------------------

WHEN_QUESTION = "Would you like the earliest available, or is there a particular day and time that suits you?"
MOVE_WHEN_QUESTION = "When would suit you instead?"


def say_line(conv, line: str, key: str = "") -> str:
    """Remember the line a tool has the agent say (an offer or a question), for repeat_last.
    `key` names the question a yes would answer ("booking:<slot>"); any other question asked
    after it means a later yes isn't an answer to it."""
    conv.state.last_said = for_patient(conv, line)
    conv.state.last_said_key = key
    return conv.state.last_said


def asked_last(conv, key: str) -> bool:
    """True if the last question a tool asked is the one `key` names."""
    return bool(key) and conv.state.last_said_key == key


def ask(conv, line: str, key: str = "") -> str:
    """A question held in code, returned as data for the model to say, and remembered."""
    return f'Say: "{say_line(conv, line, key)}" Then wait for their answer.'


def done(line: str, outcome: str) -> str:
    """A write's done line, returned only after the write happened, for the model to say."""
    return f'{outcome}. Say: "{line}" Then wait for their answer.'


def offer_line(doctor: str, slots: list[dict], today_: date) -> str:
    """'Dr. Smith has 10:30am or 2pm free tomorrow. Would either of those work?'"""

    def on(iso):
        day = short_date(iso, today_)
        return day if day in ("today", "tomorrow") else f"on {day}"

    ask_ = "Would either of those work?" if len(slots) > 1 else "Would that work?"
    if len({s["date"] for s in slots}) > 1:
        times = " or ".join(f"{say_time(s['start'])} {on(s['date'])}" for s in slots)
        return f"I could do {times} with {doctor}. {ask_}"
    times = " or ".join(say_time(s["start"]) for s in slots)
    return f"{capitalise(doctor)} has {times} free {on(slots[0]['date'])}. {ask_}"


# --- Who the record is for --------------------------------------------------------

PRONOUNS = {"her": "her", "his": "his", "their": "their"}


def for_patient(conv, text: str) -> str:
    """'your date of birth' -> 'her date of birth' when the caller is calling for someone
    else (conv.state.patient_pronoun, from verify_caller)."""
    pronoun = PRONOUNS.get(str(conv.state.patient_pronoun or "").lower())
    if not pronoun:
        return text
    req = (
        conv.state.booking_request
        if isinstance(conv.state.booking_request, dict)
        else {}
    )
    # The practice's types, or with none set, the suggested three and the type being booked.
    named = policy.appointment_types(conv) or [
        *api_client.APPOINTMENT_TYPES,
        req.get("type", ""),
    ]
    types = [f"your {t.lower()}" for t in named if t]
    for old in ("your patient record", "your record", "your date of birth", "your member ID",
                *types, "your appointment"):  # fmt: skip
        text = text.replace(old, old.replace("your", pronoun, 1))
    subject = {"her": "She's", "his": "He's", "their": "They're"}[pronoun]
    return text.replace("on your account", f"on {pronoun} account").replace(
        "You're all booked", f"{subject} all booked"
    )
