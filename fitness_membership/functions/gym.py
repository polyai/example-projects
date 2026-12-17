"""Class, membership and readback rules, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- which class to offer: the weekly timetable, classes bookable from 7 days ahead until
  1 hour before the start, classes that fit the opening hours, Off-Peak members only
  offered classes their plan covers, one offer at a time, nothing the caller has already
  turned down;
- the caller's day and time preference, as the model passes it: YYYY-MM-DD dates (checked
  with functions/dates.py), a time of day and/or an HH:MM time;
- freezes: 1 to 3 months at a time, at most policy_freeze_months_per_year months a calendar
  year, policy_freeze_fee a month, from the next billing date; cancelling: no fee, access
  until the day before the next billing date; the one retention offer before a cancellation,
  only when the business sets policy_retention_offer (functions/policy.py);
- what the caller confirms before a write: one short confirmation question naming the action
  and the item (ask_yes_no), and which details the caller has heard, so a later change is
  confirmed again (readback_changes);
- the CALL STATE block every tool response ends with.
"""

from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import dates, hours, idnv, policy

# TEMPLATE: connect your booking system. The classes, their length in minutes, and the weekly
# timetable (0 = Monday) the mock offers. A class is offered only if it fits the day's
# opening hours (functions/hours.py).
CLASS_TYPES = {"spin": 45, "yoga": 60}
TIMETABLE = {
    0: [("spin", "06:00"), ("yoga", "12:15")],
    1: [("spin", "18:00"), ("yoga", "19:00")],
    2: [("spin", "06:00"), ("yoga", "12:15")],
    3: [("spin", "18:00"), ("yoga", "19:00")],
    4: [("spin", "06:00"), ("yoga", "12:15")],
    5: [("spin", "09:00")],
    6: [("yoga", "10:00")],
}
BOOKING_WINDOW_DAYS = 7  # classes open for booking this many days ahead
BOOKING_CUTOFF_MINUTES = 60  # and close this long before the start
MAX_REJECTED_OFFERS = 4  # offered classes turned down before a message is offered

# TEMPLATE: your plans. Off-Peak covers classes starting before 4pm on weekdays, and all
# weekend classes; Anytime covers everything.
PLANS = {"off_peak": "Off-Peak", "anytime": "Anytime"}
OFF_PEAK_LAST_START = 16 * 60
OFF_PEAK_COVERS = "classes starting before 4pm on weekdays, and any class at weekends"

# TEMPLATE: freeze rules the membership system enforces. How many months a year, and the
# monthly fee while frozen, are the business's policy_* attributes (functions/policy.py).
FREEZE_MIN_MONTHS = 1
FREEZE_MAX_MONTHS = 3


@func_description(
    "[UTIL] Class, membership and readback helpers, not callable directly"
)
def gym(conv: Conversation):
    return "Gym helpers module."


def attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


# --- Today ------------------------------------------------------------------


def today(conv) -> date:
    """The gym's local date (start_function stores it as today_iso)."""
    return dates.today(conv)


def now(conv) -> datetime:
    return dates.now(conv)


# --- Parsing what the model passes ------------------------------------------


def _blank(text: str) -> bool:
    return text in ("", "na", "n/a", "none", "-", "null", "unknown")


def is_true(value) -> bool:
    return str(value or "").strip().lower() in ("true", "yes")


CLASS_CHOICES = (*CLASS_TYPES, "other")


def parse_class_type(value) -> str:
    """'spin', 'yoga' or 'other' (any other class), exactly as passed (any case); '' for
    blank or anything else."""
    text = str(value or "").strip().lower()
    return text if text in CLASS_CHOICES else ""


def parse_plan(value) -> str:
    """'off_peak' or 'anytime', exactly as passed (any case); '' for anything else."""
    text = str(value or "").strip().lower()
    return text if text in PLANS else ""


def when_wanted(conv, date_from, date_to, time_of_day, at_time):
    """The model's day and time preference, checked: ([from, to] as YYYY-MM-DD, [] for any
    day (date_from 'any') or None when no day was passed; ['part', morning|afternoon|evening],
    ['exact', 'HH:MM'], [] for any time (time_of_day 'any') or None when no time was passed;
    error). The error says what to ask or pass instead."""
    days: list[str] | None = None
    if str(date_from or "").strip().lower() == "any":
        days = []
    elif not _blank(str(date_from or "").strip().lower()):
        first, last, error = dates.check_range(conv, date_from, date_to)
        if error or first is None or last is None:
            return None, None, error
        days = [first.isoformat(), last.isoformat()]
    elif not _blank(str(date_to or "").strip().lower()):
        return (
            None,
            None,
            "date_to needs a date_from. Pass the first day too, then call again.",
        )
    wanted: list[str] | None = None
    if not _blank(str(at_time or "").strip().lower()):
        exact = dates.hhmm(at_time)
        if exact is None:
            return None, None, dates.NOT_A_TIME
        wanted = ["exact", exact.strftime("%H:%M")]
    elif not _blank(str(time_of_day or "").strip().lower()):
        part = dates.time_of_day(time_of_day)
        if part is None:
            return (
                None,
                None,
                (
                    "time_of_day must be 'morning', 'afternoon', 'evening' or 'any'. Ask which "
                    "suits, then call again."
                ),
            )
        wanted = [] if part == "any" else ["part", part]
    return days, wanted, ""


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _time_ok(hhmm: str, wanted) -> bool:
    kind, value = wanted or ("", "")
    minute = _minutes(hhmm)
    if kind == "part":
        return {
            "morning": minute < 12 * 60,
            "afternoon": 12 * 60 <= minute < 17 * 60,
            "evening": minute >= 17 * 60,
        }[value]
    if kind == "exact":
        return hhmm == value
    return True


# --- Saying things ----------------------------------------------------------


def say_date(conv, day_iso: str) -> str:
    """'Thursday, October 22nd' (with 'today' or 'tomorrow' in front when it is)."""
    day = date.fromisoformat(day_iso)
    text = f"{day.strftime('%A')}, {day.strftime('%B')} {dates.ordinal(day.day)}"
    if day == today(conv):
        return f"today, {text}"
    if day == today(conv) + timedelta(days=1):
        return f"tomorrow, {text}"
    return text


def short_date(conv, day_iso: str) -> str:
    """As briefly as a question needs: 'today', 'tomorrow', 'Friday the 23rd'
    within two weeks, else 'Friday, November 13th'."""
    day = date.fromisoformat(day_iso)
    ahead = (day - today(conv)).days
    if ahead == 0:
        return "today"
    if ahead == 1:
        return "tomorrow"
    if 0 < ahead < 14:
        return f"{day.strftime('%A')} the {dates.ordinal(day.day)}"
    return f"{day.strftime('%A')}, {day.strftime('%B')} {dates.ordinal(day.day)}"


def say_when(conv, day_iso: str, hhmm: str) -> str:
    return f"{say_date(conv, day_iso)} at {hours.say_time(hhmm)}"


def full_when(conv, day_iso: str, hhmm: str) -> str:
    """'on Sunday, November 1st at 10am', 'tomorrow, Saturday, October 31st at 9am'."""
    when = say_when(conv, day_iso, hhmm)
    return when if when.startswith(("today", "tomorrow")) else f"on {when}"


def short_when(conv, day_iso: str, hhmm: str) -> str:
    """'tomorrow at 6pm', 'on Thursday the 5th at 12:15pm'."""
    when = f"{short_date(conv, day_iso)} at {hours.say_time(hhmm)}"
    return when if when.startswith(("today", "tomorrow")) else f"on {when}"


# --- Classes ----------------------------------------------------------------


def off_peak_covers(day: date, hhmm: str) -> bool:
    return day.weekday() >= 5 or _minutes(hhmm) < OFF_PEAK_LAST_START


def plan_covers(plan: str, day: date, hhmm: str) -> bool:
    return plan != "off_peak" or off_peak_covers(day, hhmm)


def bookable(conv, class_type: str, day: date, hhmm: str) -> bool:
    """On the timetable, inside the booking window, at least an hour away, and within the
    day's opening hours."""
    if (class_type, hhmm) not in TIMETABLE.get(day.weekday(), []):
        return False
    start = datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time())
    ahead = start - now(conv)
    if ahead < timedelta(minutes=BOOKING_CUTOFF_MINUTES):
        return False
    if day > today(conv) + timedelta(days=BOOKING_WINDOW_DAYS):
        return False
    return hours.fits(conv, day, hhmm, CLASS_TYPES[class_type])


def _classes(conv, class_type: str, start: date, end: date, declined=()):
    day = start
    while day <= end:
        for ctype, hhmm in TIMETABLE.get(day.weekday(), []):
            if ctype == class_type and bookable(conv, ctype, day, hhmm):
                if f"{day.isoformat()} {hhmm}" not in declined:
                    yield day, hhmm
        day += timedelta(days=1)


def _pick(found: list, wanted):
    """The first class that fits the time wanted; for an exact time with none, the nearest
    time on the first day that has any."""
    exact = [s for s in found if _time_ok(s[1], wanted)]
    if exact:
        return exact[0]
    if wanted and wanted[0] == "exact" and found:
        first_day = [s for s in found if s[0] == found[0][0]]
        target = _minutes(wanted[1])
        return min(first_day, key=lambda s: abs(_minutes(s[1]) - target))
    return None


def find_class(
    conv, class_type: str, days, wanted, declined=(), plan: str = ""
) -> tuple[dict | None, str]:
    """The one class to offer, and anything to tell the caller about it. `days` and `wanted`
    are what when_wanted returned.

    Returns ({'date', 'time'}, note), or (None, note) when nothing can be offered; the note
    then says why and what to do. The note is empty when the class matches what was asked.
    """
    declined = set(declined)
    wanted = tuple(wanted or ("", ""))
    first = today(conv)
    last = first + timedelta(days=BOOKING_WINDOW_DAYS)
    asked = (date.fromisoformat(days[0]), date.fromisoformat(days[1])) if days else None

    every = list(_classes(conv, class_type, first, last, declined))
    covered = [s for s in every if plan_covers(plan, *s)]
    if not covered:
        return None, (
            f"No {class_type} class can be booked in the next {BOOKING_WINDOW_DAYS} days"
            f"{' on Off-Peak' if plan == 'off_peak' and every else ''}. Say so, and offer the "
            "other class or a message for the club team (call start_message)."
        )

    def in_asked(s):
        return asked is None or asked[0] <= s[0] <= asked[1]

    picked = _pick([s for s in covered if in_asked(s)], wanted)
    if picked:
        note = ""
        if wanted[0] == "exact" and picked[1] != wanted[1]:
            note = (
                f"There's no {class_type} at {hours.say_time(wanted[1])} then; "
                f"{hours.say_time(picked[1])} is the nearest. Say so briefly."
            )
        return {"date": picked[0].isoformat(), "time": picked[1]}, note

    # Nothing covered in what they asked for: the nearest covered class after it.
    start = max(asked[0], first) if asked else first
    later = [s for s in covered if s[0] >= start]
    picked = _pick(later, wanted) or (later[0] if later else covered[0])
    slot = {"date": picked[0].isoformat(), "time": picked[1]}
    nearest = short_when(conv, slot["date"], slot["time"]).removeprefix("on ")

    uncovered = _pick([s for s in every if in_asked(s)], wanted)
    if uncovered and plan == "off_peak":
        when = short_when(conv, uncovered[0].isoformat(), uncovered[1])
        said = (
            f"The {class_type} class {when} isn't covered by Off-Peak, which covers "
            f"{OFF_PEAK_COVERS}. The nearest Off-Peak {class_type} class is "
            f"{short_when(conv, slot['date'], slot['time'])}."
        )
        return slot, f'Say this first, word for word: "{said}"'
    if asked and asked[0] > last:
        why = f"Classes open for booking {BOOKING_WINDOW_DAYS} days ahead, so that day can't be booked yet"
    elif asked and asked[0] == asked[1]:
        day = asked[0]
        if hours.shifts_on(conv, day) == []:
            why = f"We're closed on {day.strftime('%A')}s"
        elif asked[0] == first:
            why = f"There's no {class_type} class left to book today"
        else:
            part = f" in the {wanted[1]}" if wanted[0] == "part" else ""
            why = f"There's no {class_type} class on {day.strftime('%A')}{part}"
    elif declined:
        why = "That was the last class that matched"
    else:
        why = f"There's no {class_type} class then"
    return slot, f"{why}; {nearest} is the nearest. Say so briefly."


def timetable_text(class_type: str) -> str:
    """'spin: Monday 6am, Tuesday 6pm, ...' from the timetable in code."""
    parts = []
    for day_index, classes in sorted(TIMETABLE.items()):
        for ctype, hhmm in classes:
            if ctype == class_type:
                parts.append(
                    f"{hours.DAYS[day_index].capitalize()} {hours.say_time(hhmm)}"
                )
    return ", ".join(parts)


# --- Memberships ------------------------------------------------------------


def next_billing(member: dict, on: date) -> date:
    """The member's next billing date after `on`."""
    day = int(member["billing_day"])
    candidate = date(on.year, on.month, min(day, 28))
    if candidate <= on:
        y, m = (on.year + 1, 1) if on.month == 12 else (on.year, on.month + 1)
        candidate = date(y, m, min(day, 28))
    return candidate


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + int(months)
    return date(d.year + m // 12, m % 12 + 1, min(d.day, 28))


def freeze_months_left(conv, member: dict) -> int:
    per_year = policy.freeze_months_per_year(conv)
    return max(0, per_year - int(member.get("freeze_months_used", 0)))


def plan_label(plan: str) -> str:
    return PLANS.get(plan, "membership")


def retention_offer(conv, member: dict) -> tuple[str, str]:
    """The one offer before a cancellation: ('freeze', text), ('off_peak', text) or ('', '').
    None at all unless the business sets policy_retention_offer."""
    if not policy.retention_offer_on(conv):
        return "", ""
    left = freeze_months_left(conv, member)
    if left:
        months = f"up to {left} month{'s' if left != 1 else ''}"
        fee = policy.freeze_fee_words(conv)
        return "freeze", f"freeze it for {months}{' ' + fee if fee else ''} instead"
    if member.get("plan") == "anytime":
        return "off_peak", "switch you to Off-Peak instead"
    return "", ""


# --- Readbacks --------------------------------------------------------------


def readback_changes(conv, key: str, fields: list[tuple[str, str]]) -> tuple[dict, str]:
    """{label: value} for what the caller hasn't heard yet, and the mode: "full" the
    first time, "changes" when some fields changed, "none" when nothing did."""
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    last = store.get(key)
    current = {name: value for name, value in fields if value}
    conv.state.readbacks = {**store, key: current}
    if last is None:
        return current, "full"
    changed = {
        name: value for name, value in current.items() if last.get(name) != value
    }
    return changed, ("changes" if changed else "none")


def readback_is_current(conv, key: str, fields: list[tuple[str, str]]) -> bool:
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    return store.get(key) == {name: value for name, value in fields if value}


def forget_readback(conv, key: str) -> None:
    store = dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}
    store.pop(key, None)
    conv.state.readbacks = store


# --- Confirmations -------------------------------------------------------------


def ask_again(question: str, on_yes: str, tool: str) -> str:
    """The caller hedged ("hmm", "I think so?") or asked something back, so there's no yes
    yet: give the same question back, word for word, and write nothing. An acknowledgement
    ("okay", "sure") to the question is a yes and never comes here."""
    return (
        f'NOT DONE YET: no clear yes yet. Ask "{question}?" if you haven\'t yet this turn, then '
        f"wait for their answer. Don't call {tool} again until they've answered. {on_yes}"
    )


def ask_yes_no(question: str, also_changed: str = "", lead: str = "") -> str:
    """A write tool's confirmation: one short confirmation question naming the action and
    the item. The question is the readback; only a changed detail the question doesn't
    name (also_changed) or a required notice (lead) comes before it."""
    before = " ".join(
        x
        for x in (
            lead,
            f"Say only what else changed ({also_changed})." if also_changed else "",
        )
        if x
    )
    if before:
        return (
            f"{before} Then ask: '{question}?' End your reply with that question and "
            "wait for the answer."
        )
    return (
        f"Ask just this, with no readback before it: '{question}?' End your reply "
        "with that question and wait for the answer."
    )


# --- Call state -------------------------------------------------------------


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {idnv.state_line(conv)}",
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
