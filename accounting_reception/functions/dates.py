"""Today, now, and checks on the dates and times the model passes.

start_function stores the business's local date and time (from the `timezone` attribute).
The model turns what the caller said into a YYYY-MM-DD date (with the date guide) or an
HH:MM time; code only checks the value is real, not past and allowed, and reads it back
with its weekday so the caller can correct it.
"""

import re
from datetime import date, datetime, time, timedelta

from _gen import *  # <AUTO GENERATED>

TIMES_OF_DAY = ("morning", "afternoon", "evening", "any")


@func_description("[UTIL] Date and time helpers, not callable directly")
def dates(conv: Conversation):
    return "Date helpers module."


def attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


def blank(text) -> bool:
    return str(text or "").strip().lower() in (
        "",
        "na",
        "n/a",
        "none",
        "-",
        "null",
        "unknown",
    )


def today(conv) -> date:
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (TypeError, ValueError):
        return date.today()


def now(conv) -> datetime:
    try:
        return datetime.fromisoformat(conv.state.now_iso)
    except (TypeError, ValueError):
        return datetime.combine(today(conv), datetime.now().time())


def ordinal(n: int) -> str:
    suffix = (
        "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"{n}{suffix}"


def iso(value) -> date | None:
    """The model's YYYY-MM-DD as a date; None if it isn't exactly that."""
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def hhmm(value) -> time | None:
    """The model's HH:MM (24-hour) as a time; None if it isn't exactly that."""
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{2}:\d{2}", text):
        return None
    try:
        return time.fromisoformat(text)
    except ValueError:
        return None


NOT_A_DATE = (
    "The date must be YYYY-MM-DD. Work it out from the date guide; if what the caller said "
    "could be more than one day, ask them which, then call again."
)
NOT_A_TIME = (
    "The time must be HH:MM in 24-hour form (2:30pm is 14:30). If the caller didn't say am or "
    "pm and it isn't clear, ask them, then call again."
)


def check_day(conv, value, *, past_ok: bool = False) -> tuple[date | None, str]:
    """(day, "") for a real YYYY-MM-DD that isn't past (unless past_ok), else (None, what
    to do). Policy checks (how far ahead, open days) stay with the caller of this."""
    day = iso(value)
    if day is None:
        return None, NOT_A_DATE
    if not past_ok and day < today(conv):
        return None, (
            f"{say_date(conv, day)} has already passed. Ask the caller which date they mean, "
            "then call again."
        )
    return day, ""


def check_range(conv, date_from, date_to, *, past_ok: bool = False):
    """(first, last, "") for two dates in order, else (None, None, what to do). A blank
    date_to means the one day."""
    first, error = check_day(conv, date_from, past_ok=past_ok)
    if error:
        return None, None, error
    if blank(date_to):
        return first, first, ""
    last, error = check_day(conv, date_to, past_ok=past_ok)
    if error:
        return None, None, error
    if last < first:
        return (
            None,
            None,
            "date_to is before date_from. Check the dates, then call again.",
        )
    return first, last, ""


def time_of_day(value) -> str | None:
    """One of TIMES_OF_DAY; None for anything else."""
    text = str(value or "").strip().lower()
    return text if text in TIMES_OF_DAY else None


def say_date(conv, day: date) -> str:
    """'Saturday, May 22nd', with the year when it isn't this year."""
    text = f"{day.strftime('%A')}, {day.strftime('%B')} {ordinal(day.day)}"
    if day.year != today(conv).year:
        text += f", {day.year}"
    return text


def short_date(conv, day: date) -> str:
    """As briefly as a question needs it: 'tomorrow', 'Thursday the 5th' within two
    weeks, else the full date."""
    ahead = (day - today(conv)).days
    if ahead == 0:
        return "today"
    if ahead == 1:
        return "tomorrow"
    if 0 < ahead < 14:
        return f"{day.strftime('%A')} the {ordinal(day.day)}"
    return say_date(conv, day)


def say_time(at: time) -> str:
    """'9am', '2:30pm', 'noon'."""
    if at.hour == 12 and at.minute == 0:
        return "noon"
    hour = at.hour % 12 or 12
    suffix = "am" if at.hour < 12 else "pm"
    return f"{hour}{suffix}" if at.minute == 0 else f"{hour}:{at.minute:02d}{suffix}"


def date_guide(day: date, days: int = 14) -> str:
    """The dates the model needs to turn "Thursday", "next Friday" or "the 22nd" into
    YYYY-MM-DD without doing calendar arithmetic."""
    ahead = [day + timedelta(days=n) for n in range(1, days + 1)]
    listing = ", ".join(
        f"{d.strftime('%A %B')} {d.day} = {d.isoformat()}" for d in ahead
    )
    return (
        f"Today = {day.strftime('%A')} {day.isoformat()}. Next {days} days: {listing}."
    )
