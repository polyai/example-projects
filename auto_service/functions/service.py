"""Shop rules, readbacks and the call-state block, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- the services, which can be waited for (short jobs only) and which get a loaner
  (all-day jobs only);
- the do-not-drive signs: once one is heard, the car comes in only as a tow-in;
- which slot to offer: the slot calendar, the opening hours (a slot must end by
  closing), the notice and how far ahead (policy_* attributes), what's already
  booked, one offer at a time, nothing the caller has already turned down;
- the caller's day and time preference, which the model passes as YYYY-MM-DD dates, a
  time of day and an HH:MM time; code checks them and picks a slot from the calendar;
- what the caller confirms before a write: one short question naming
  the action and the item (ask_yes_no), and which details the caller has heard,
  so a later change is confirmed again (readback_changes);
- the CALL STATE block every tool response ends with.
"""

from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, hours, idnv, policy

# TEMPLATE: the services your shop books, and which can be waited for or get a loaner.
SERVICES = {
    "oil_change": {"label": "oil change", "wait": True, "loaner": False},
    "tire_rotation": {"label": "tire rotation", "wait": True, "loaner": False},
    "brake_inspection": {"label": "brake inspection", "wait": True, "loaner": False},
    "battery_test": {"label": "battery test", "wait": True, "loaner": False},
    "recall_check": {"label": "recall check", "wait": True, "loaner": False},
    "alignment": {"label": "alignment", "wait": False, "loaner": False},
    "diagnostic": {"label": "diagnostic", "wait": False, "loaner": True},
    "maintenance": {"label": "maintenance service", "wait": False, "loaner": True},
}
# TEMPLATE: connect your shop calendar. Mock slot calendar: start times on weekdays and on
# Saturday. A slot is offered only if it ends by closing time that day (functions/hours.py).
SLOT_TIMES = {
    "weekday": ["08:00", "09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00"],
    "saturday": ["08:00", "09:00", "10:00", "11:00", "12:00"],
}
SLOT_MINUTES = 60  # a slot must end by closing time
# Notice and how far ahead: policy_min_booking_notice_hours and policy_booking_horizon_days
# (functions/policy.py).
MAX_REJECTED_OFFERS = (
    4  # offered times turned down before the caller is offered a message
)

# TEMPLATE: have your technicians approve this list. Any of these means the car must not be
# driven: it comes in on a tow truck.
WARNING_SIGNS = {
    "brakes_failing": "brakes failing or the pedal sinking",
    "smoke_or_burning": "smoke or a burning smell",
    "flashing_check_engine": "a flashing check-engine light",
    "overheating": "overheating or steam",
    "fuel_leak": "a fuel leak or strong fuel smell",
    "steering_failure": "steering failure",
    "oil_pressure_light": "the oil pressure warning light",
}


@func_description("[UTIL] Shop rules and readback helpers, not callable directly")
def service(conv: Conversation):
    return "Shop rules module."


def attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


# --- Parsing what the model passes ------------------------------------------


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


ARRIVALS = ("wait", "drop_off")
RIDES = ("none", "loaner")


def one_of(value, allowed) -> str | None:
    """The model's value if it's exactly one of `allowed` (any case), "" when empty, None for
    anything else (the tool then says which values it takes)."""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    return text if text in allowed else None


def parse_service(value) -> str | None:
    return one_of(value, SERVICES)


def parse_arrival(value) -> str | None:
    return one_of(value, ARRIVALS)


def parse_ride(value) -> str | None:
    """'none', 'loaner', '' if not said, None for anything else."""
    return one_of(value, RIDES)


def parse_warning_sign(value) -> str | None:
    """One of WARNING_SIGNS, "" for none (empty or 'none'), None for anything else."""
    sign = one_of(value, (*WARNING_SIGNS, "none"))
    return "" if sign == "none" else sign


def must_be(name: str, allowed) -> str:
    return f"{name} must be one of: {', '.join(allowed)}. Call again with the one that fits."


def label(service_key: str) -> str:
    return SERVICES.get(service_key, {}).get("label", "service")


def article(service_key: str) -> str:
    return "an" if label(service_key)[0] in "aeiou" else "a"


def can_wait(service_key: str) -> bool:
    return bool(SERVICES.get(service_key, {}).get("wait"))


def loaner_ok(service_key: str) -> bool:
    return bool(SERVICES.get(service_key, {}).get("loaner"))


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def time_wanted(part: str, at: str) -> tuple[str, str]:
    """('exact', 'HH:MM') for a checked time, ('part', 'morning'|'afternoon'|'evening'), or
    ('', '') for any time."""
    if at:
        return "exact", at
    if part in ("morning", "afternoon", "evening"):
        return "part", part
    return "", ""


def _time_ok(hhmm: str, wanted: tuple[str, str]) -> bool:
    kind, value = wanted
    minute = _minutes(hhmm)
    if kind == "part":
        return {
            "morning": minute < 12 * 60,
            "afternoon": minute >= 12 * 60,
            "evening": minute >= 16 * 60,
        }[value]
    if kind == "exact":
        return hhmm == value
    return True


# --- Saying things ----------------------------------------------------------


def say_date(conv, day_iso: str) -> str:
    day = date.fromisoformat(day_iso)
    text = dates.say_date(conv, day)
    if day == dates.today(conv):
        return f"today, {text}"
    if day == dates.today(conv) + timedelta(days=1):
        return f"tomorrow, {text}"
    return text


def short_date(conv, day_iso: str) -> str:
    """As briefly as a question needs: 'today', 'tomorrow', 'Friday the 23rd'
    within two weeks, else 'Friday, November 13th'."""
    return dates.short_date(conv, date.fromisoformat(day_iso))


def say_when(conv, day_iso: str, hhmm: str) -> str:
    return f"{say_date(conv, day_iso)} at {hours.say_time(hhmm)}"


def short_when(conv, day_iso: str, hhmm: str) -> str:
    when = f"{short_date(conv, day_iso)} at {hours.say_time(hhmm)}"
    return when if when.startswith(("today", "tomorrow")) else f"on {when}"


def say_code(code: str) -> str:
    """'4127' -> 'T A, four one two seven'."""
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    return "T A, " + " ".join(words[int(d)] for d in str(code) if d.isdigit())


# --- Choosing a slot --------------------------------------------------------


def slot_times(day: date) -> list[str]:
    if day.weekday() == 6:
        return []
    return list(SLOT_TIMES["saturday" if day.weekday() == 5 else "weekday"])


def open_slots(conv, day: date) -> list[str]:
    """Start times free on `day`, earliest first."""
    if day < dates.today(conv) or day > dates.today(conv) + timedelta(
        days=policy.booking_horizon_days(conv)
    ):
        return []
    taken = api_client.taken_times(conv, day)
    soonest = None
    if day == dates.today(conv):
        moment = dates.now(conv) + timedelta(hours=policy.booking_notice_hours(conv))
        soonest = moment.hour * 60 + moment.minute
    return [
        t
        for t in slot_times(day)
        if t not in taken
        and hours.fits(conv, day, t, SLOT_MINUTES)
        and (soonest is None or _minutes(t) >= soonest)
    ]


def _slots(conv, start: date, end: date, declined):
    day = start
    while day <= end:
        for t in open_slots(conv, day):
            if f"{day.isoformat()} {t}" not in declined:
                yield day, t
        day += timedelta(days=1)


def _pick(found: list, wanted: tuple[str, str]):
    """The first slot that fits the time wanted; for an exact time with none free, the
    nearest time on the first day that has any."""
    exact = [s for s in found if _time_ok(s[1], wanted)]
    if exact:
        return exact[0]
    if wanted[0] == "exact" and found:
        first_day = [s for s in found if s[0] == found[0][0]]
        target = _minutes(wanted[1])
        return min(first_day, key=lambda s: abs(_minutes(s[1]) - target))
    return None


def find_slot(
    conv, first_day: date | None, last_day: date | None, part: str, at: str, declined=()
) -> tuple[dict | None, str]:
    """The one slot to offer, and anything to tell the caller about it.

    first_day..last_day are the checked days the caller asked for (None for the soonest),
    part a time of day and at an HH:MM time, both already checked. Returns ({'date',
    'time'}, note), or (None, note) when nothing can be offered; the note then says why
    and what to do. The note is empty when the slot matches what the caller asked for.
    """
    declined = set(declined)
    wanted = time_wanted(part, at)
    first = dates.today(conv)
    last = dates.today(conv) + timedelta(days=policy.booking_horizon_days(conv))
    asked = (first_day, last_day or first_day) if first_day else None
    nothing = (
        f"Nothing is available in the next {policy.booking_horizon_days(conv)} days. Say so and offer to take a "
        "message for the service team (call start_message)."
    )

    start = max(asked[0], first) if asked else first
    end = min(asked[1], last) if asked else last
    in_range = list(_slots(conv, start, end, declined)) if start <= end else []
    picked = _pick(in_range, wanted)
    if picked:
        note = ""
        if wanted[0] == "exact" and picked[1] != wanted[1]:
            note = (
                f"{hours.say_time(wanted[1])} isn't available; {hours.say_time(picked[1])} is the "
                "nearest. Say so briefly."
            )
        return {"date": picked[0].isoformat(), "time": picked[1]}, note

    later = list(_slots(conv, start, last, declined))
    picked = _pick(later, wanted) or (later[0] if later else None)
    if not picked:
        anything = list(_slots(conv, first, last, declined))
        if not anything:
            return None, nothing
        picked = anything[0]
    slot = {"date": picked[0].isoformat(), "time": picked[1]}

    part = f" in the {wanted[1]}" if wanted[0] == "part" else ""
    if wanted[0] == "exact":
        part = f" at {hours.say_time(wanted[1])}"
    if asked and asked[0] == asked[1]:
        day = asked[0]
        if hours.shifts_on(conv, day) == [] or not slot_times(day):
            why = f"We're closed on {day.strftime('%A')}s"
        elif day > last:
            why = f"We book up to {policy.booking_horizon_days(conv)} days ahead"
        else:
            why = f"Nothing is available {short_date(conv, day.isoformat())}{part}"
    elif asked:
        why = f"Nothing is available that week{part}"
    elif declined:
        why = "That was the last time that matched"
    else:
        why = f"Nothing is available{part} soon"
    nearest = short_when(conv, slot["date"], slot["time"]).removeprefix("on ")
    return slot, f"{why}; {nearest} is the nearest. Say so briefly."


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


# --- Confirmations ---------------------------------------------------------------


def ask_again(question: str, on_yes: str) -> str:
    """The caller hedged ("hmm", "I think so?") or asked something back, not a yes or an
    acknowledgement: the same question goes back word for word, so it isn't reworded into
    something that isn't a question, and nothing is written."""
    return (
        f'NOT DONE YET: no yes yet. Answer anything they asked, then ask "{question}?" word '
        f"for word and wait for their answer. {on_yes}"
    )


def ask_yes_no(question: str, also_changed: str = "", lead: str = "") -> str:
    """A write tool's confirmation: one short question naming the action and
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


def is_true(value) -> bool:
    return str(value or "").strip().lower() == "true"


# --- Names and numbers --------------------------------------------------------


def clean_name(value) -> str:
    name = " ".join(str(value or "").split())
    if blank(name):
        return ""
    return " ".join(w.capitalize() if w.islower() else w for w in name.split())


def clean_text(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if blank(text) else text


# --- Do not drive -------------------------------------------------------------


def do_not_drive_line(conv) -> str:
    """The safety line, said first whenever a do-not-drive sign comes up."""
    return (
        "Please don't drive the car, not even a short way: it needs to come in on a tow truck. "
        "If you're on the road, pull over where it's safe and turn your hazards on, and if anyone "
        f"is hurt or there's a fire, call {policy.emergency_number(conv)} now."
    )


def flag_do_not_drive(conv, sign: str) -> None:
    conv.state.do_not_drive_sign = sign
    conv.write_metric("DO_NOT_DRIVE", sign)


# --- Call state -------------------------------------------------------------


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {idnv.state_line(conv)}",
    ]
    if conv.state.do_not_drive_sign:
        lines.append("- Do-not-drive sign: yes. The car comes in only as a tow-in.")
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
