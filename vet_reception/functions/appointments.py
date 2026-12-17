"""Appointment rules, readbacks and the call-state block, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- which slot to offer: the slot calendar per visit type, the opening hours (a
  visit must end by closing), checkups and vaccine visits from the next day, sick
  visits today at least 30 minutes ahead, a 60-day window, what's already
  booked, one offer at a time, nothing the caller has already turned down;
- the caller's day and time preference, which the model passes as a YYYY-MM-DD date and
  a time of day or HH:MM time; code checks them and picks a slot from the calendar;
- only dogs and cats are booked; a vaccine-only visit needs a checkup here in the
  last 12 months, otherwise the vaccine is given at a checkup;
- less than 24 hours' notice to move or cancel brings in the cancellation policy;
- which upcoming appointment the caller means;
- what the caller confirms before a write: one short question naming the
  action and the item (ask_yes_no), and which details the caller has heard,
  so a later change is confirmed again (readback_changes);
- the CALL STATE block every tool response ends with.
"""

import re
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, hours, idnv

VISIT_TYPES = {
    "wellness_exam": {"label": "checkup", "minutes": 30},
    "vaccine_visit": {"label": "vaccine visit", "minutes": 15},
    "sick_visit": {"label": "sick visit", "minutes": 30},
}
# TEMPLATE: connect your scheduler. Mock slot calendar: the times each visit type can start,
# on weekdays and at the weekend. A slot is offered only if the visit ends by closing time
# that day (functions/hours.py).
SLOT_TIMES = {
    "wellness_exam": {
        "weekday": ["09:00", "10:00", "14:00", "15:00"],
        "weekend": ["09:00", "10:00"],
    },
    "vaccine_visit": {"weekday": ["08:30", "13:00", "17:00"], "weekend": ["12:00"]},
    "sick_visit": {"weekday": ["11:30", "16:30"], "weekend": ["11:00"]},
}
SPECIES = ("dog", "cat")  # TEMPLATE: the animals your clinic sees
VACCINE_EXAM_MONTHS = (
    12  # a vaccine-only visit needs a checkup here within this many months
)
SICK_LEAD_MINUTES = 30  # a sick visit today starts at least this far ahead
BOOKING_WINDOW_DAYS = 60  # nothing is offered further ahead than this
MAX_REJECTED_OFFERS = (
    4  # offered times turned down before the caller is offered a message
)


@func_description(
    "[UTIL] Appointment rules and readback helpers, not callable directly"
)
def appointments(conv: Conversation):
    return "Appointment helpers module."


def attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


def emergency_line(conv) -> str:
    """Where to go in an emergency (emergency_care_info), or '' when blank: the caller is then
    told to go to the nearest emergency vet, with no name or number made up."""
    return attr(conv, "emergency_care_info")


# --- Parsing what the model passes ------------------------------------------


def one_of(value, allowed) -> str | None:
    """The model's value if it's exactly one of `allowed` (any case), "" when empty, None for
    anything else (the tool then says which values it takes)."""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    return text if text in allowed else None


def must_be(name: str, allowed) -> str:
    return f"{name} must be one of: {', '.join(allowed)}. Call again with the one that fits."


def parse_visit_type(value) -> str | None:
    return one_of(value, VISIT_TYPES)


def parse_species(value) -> str | None:
    """'dog', 'cat' or 'other' (any other animal), "" if empty, None for anything else."""
    return one_of(value, (*SPECIES, "other"))


def parse_when(time) -> tuple[str, str] | None:
    """(part, at) from the model's time: a time of day ('morning', ...) or HH:MM; ('', '')
    when empty; None for anything else."""
    if not str(time or "").strip():
        return "", ""
    part, at = dates.time_of_day(time), dates.hhmm(time)
    if not part and not at:
        return None
    return (part or "", at.strftime("%H:%M") if at else "")


def take_when(conv, target: dict, date_value, time_value) -> str:
    """Store the checked date (target['day'], YYYY-MM-DD) and time (target['time']: a time of
    day or HH:MM) the model passed; empty keeps what was there. Returns what to fix, or ""."""
    when = parse_when(time_value)
    if when is None:
        return TIME_VALUES
    day = None
    if str(date_value or "").strip():
        day, error = dates.check_day(conv, date_value)
        if error:
            return error
    if day:
        target["day"] = day.isoformat()
    if any(when):
        target["time"] = when[0] or when[1]
    return ""


def slot_for(conv, visit_type: str, target: dict, declined=(), ignore_id: str = ""):
    """find_slot for the day and time stored by take_when."""
    time = target["time"]
    part = time if time in dates.TIMES_OF_DAY else ""
    at = time if dates.hhmm(time) else ""
    return find_slot(conv, visit_type, target["day"], part, at, declined, ignore_id)


def offered_mismatch(slot_date, slot_time, offer: dict) -> str | None:
    """None when the model's slot_date/slot_time are empty or the offered slot; "" when they
    name another time; an error to send back when they aren't YYYY-MM-DD / HH:MM."""
    day, at = dates.iso(slot_date), dates.hhmm(slot_time)
    if str(slot_date or "").strip() and not day:
        return dates.NOT_A_DATE
    if str(slot_time or "").strip() and not at:
        return dates.NOT_A_TIME
    if (day and day.isoformat() != offer["date"]) or (
        at and at.strftime("%H:%M") != offer["time"]
    ):
        return ""
    return None


TIME_VALUES = (
    f"time must be one of: {', '.join(dates.TIMES_OF_DAY)}, or HH:MM in 24-hour form (2:30pm "
    "is 14:30). If the caller didn't say am or pm and it isn't clear, ask them, then call again."
)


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
    return f"{short_date(conv, day_iso)} at {hours.say_time(hhmm)}"


def label(visit_type: str) -> str:
    return VISIT_TYPES.get(visit_type, {}).get("label", "appointment")


def article(visit_type: str) -> str:
    return "an" if label(visit_type)[0] in "aeiou" else "a"


def describe(conv, appointment: dict) -> str:
    """ "Mochi's checkup on Friday, October 16th at 10am"."""
    v = appointment["visit_type"]
    when = say_when(conv, appointment["date"], appointment["time"])
    pet = appointment.get("pet_name") or ""
    what = f"{pet}'s {label(v)}" if pet else f"{article(v)} {label(v)}"
    return f"{what} on {when}".replace(" on today", " today").replace(
        " on tomorrow", " tomorrow"
    )


def short_describe(appointment: dict) -> str:
    """ "Mochi's checkup" or "your checkup"."""
    pet = appointment.get("pet_name") or ""
    return (
        f"{pet}'s {label(appointment['visit_type'])}"
        if pet
        else f"your {label(appointment['visit_type'])}"
    )


# --- Choosing a slot --------------------------------------------------------


def earliest_day(conv, visit_type: str) -> date:
    """Sick visits can be today; checkups and vaccine visits start from tomorrow."""
    return (
        dates.today(conv)
        if visit_type == "sick_visit"
        else dates.today(conv) + timedelta(days=1)
    )


def slot_times(visit_type: str, day: date) -> list[str]:
    times = SLOT_TIMES[visit_type]
    return list(times["weekend"] if day.weekday() >= 5 else times["weekday"])


def open_slots(conv, visit_type: str, day: date, ignore_id: str = "") -> list[str]:
    """Start times free on `day` for this visit type, earliest first."""
    if day < earliest_day(conv, visit_type) or day > dates.today(conv) + timedelta(
        days=BOOKING_WINDOW_DAYS
    ):
        return []
    taken = api_client.taken_times(conv, visit_type, day, ignore_id)
    length = VISIT_TYPES[visit_type]["minutes"]
    soonest = None
    if day == dates.today(conv):
        moment = dates.now(conv) + timedelta(minutes=SICK_LEAD_MINUTES)
        soonest = moment.hour * 60 + moment.minute
    return [
        t
        for t in slot_times(visit_type, day)
        if t not in taken
        and hours.fits(conv, day, t, length)
        and (soonest is None or _minutes(t) >= soonest)
    ]


def _slots(conv, visit_type, start: date, end: date, declined, ignore_id):
    day = start
    while day <= end:
        for t in open_slots(conv, visit_type, day, ignore_id):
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
    conv,
    visit_type: str,
    day_iso: str,
    part: str,
    at: str,
    declined=(),
    ignore_id: str = "",
) -> tuple[dict | None, str]:
    """The one slot to offer, and anything to tell the caller about it.

    day_iso is the checked day the caller asked for ('' for the soonest; nothing free that
    day offers the nearest later time), part a time of day and at an HH:MM time, both
    already checked. Returns ({'date', 'time'}, note), or (None, note) when nothing can be offered;
    the note then says why and what to do. The note is empty when the slot
    matches what the caller asked for.
    """
    declined = set(declined)
    wanted = time_wanted(part, at)
    first = earliest_day(conv, visit_type)
    last = dates.today(conv) + timedelta(days=BOOKING_WINDOW_DAYS)
    asked_day = dates.iso(day_iso)
    asked = (asked_day, asked_day) if asked_day else None
    nothing = (
        f"Nothing is available for {article(visit_type)} {label(visit_type)} in the next "
        f"{BOOKING_WINDOW_DAYS} days. Say so and offer to take a message for the clinic team "
        "(call start_message)."
    )

    start = max(asked[0], first) if asked else first
    end = min(asked[1], last) if asked else last
    in_range = (
        list(_slots(conv, visit_type, start, end, declined, ignore_id))
        if start <= end
        else []
    )
    picked = _pick(in_range, wanted)
    if picked:
        note = ""
        if wanted[0] == "exact" and picked[1] != wanted[1]:
            note = (
                f"{hours.say_time(wanted[1])} isn't available; {hours.say_time(picked[1])} is the "
                "nearest. Say so briefly."
            )
        return {"date": picked[0].isoformat(), "time": picked[1]}, note

    later = list(_slots(conv, visit_type, start, last, declined, ignore_id))
    picked = _pick(later, wanted) or (later[0] if later else None)
    if not picked:
        anything = list(_slots(conv, visit_type, first, last, declined, ignore_id))
        if not anything:
            return None, nothing
        picked = anything[0]
    slot = {"date": picked[0].isoformat(), "time": picked[1]}

    part = f" in the {wanted[1]}" if wanted[0] == "part" else ""
    if wanted[0] == "exact":
        part = f" at {hours.say_time(wanted[1])}"
    if asked and asked[0] == asked[1]:
        day = asked[0]
        if hours.shifts_on(conv, day) == []:
            why = f"We're closed on {day.strftime('%A')}s"
        elif day < first:
            why = (
                "Checkups and vaccine visits are booked from tomorrow onwards; same-day visits "
                "are for sick pets"
            )
        else:
            why = f"Nothing is available {short_date(conv, day.isoformat())}{part}"
    elif asked:
        why = f"Nothing is available that week{part}"
    elif declined:
        why = "That was the last time that matched"
    else:
        why = f"Nothing is available{part} soon"
    nearest = short_when(conv, slot["date"], slot["time"])
    return slot, f"{why}; {nearest} is the nearest. Say so briefly."


def notice_hours(conv) -> int:
    """policy_cancellation_notice in hours ("24 hours", "2 days", "48"); 0 when blank or
    unreadable (no notice rule)."""
    text = attr(conv, "policy_cancellation_notice").lower()
    match = re.search(r"(\d+)\s*(day|hour|hr|h\b)?", text)
    if not match:
        return 0
    return int(match.group(1)) * (24 if (match.group(2) or "").startswith("day") else 1)


def cancellation_policy(conv) -> str:
    """The policy as a sentence, from policy_cancellation_notice and policy_cancellation_fee;
    empty when there's no notice rule."""
    notice = attr(conv, "policy_cancellation_notice")
    if not notice_hours(conv):
        return ""
    fee = attr(conv, "policy_cancellation_fee")
    owner = f"{notice}'" if notice.endswith("s") else notice
    line = f"We ask for {owner} notice to change or cancel"
    return (
        f"{line}, and a late change or a missed visit may cost {fee}."
        if fee
        else f"{line}."
    )


def is_late_notice(conv, appointment: dict) -> bool:
    hours_needed = notice_hours(conv)
    if not hours_needed:
        return False
    start = datetime.fromisoformat(f"{appointment['date']}T{appointment['time']}")
    return start - dates.now(conv) < timedelta(hours=hours_needed)


def late_notice_line(conv, appointment: dict) -> str:
    """The cancellation policy, when the appointment is inside the notice period."""
    if not is_late_notice(conv, appointment):
        return ""
    return (
        "This is inside the notice period. Before the question, tell the caller: "
        f'"{cancellation_policy(conv)}"'
    )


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


# --- Confirmations ---------------------------------------------------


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


# --- Existing appointments --------------------------------------------------


def upcoming(conv) -> list[dict]:
    client = idnv.customer(conv)
    if not client:
        return []
    return api_client.list_appointments(conv, client["id"])


def selected(conv) -> dict | None:
    wanted = conv.state.selected_appointment_id
    return next((a for a in upcoming(conv) if a["id"] == wanted), None)


def select_for_task(conv, task: str) -> str:
    """Pick the appointment a move or cancel is about. One: selected. Several: the
    soonest is selected and the others are named. None: no dead end."""
    conv.state.selected_appointment_id = ""
    listed = upcoming(conv)
    if not listed:
        conv.write_metric("NO_UPCOMING_APPOINTMENT", task)
        conv.exit_flow()
        return (
            "There's no upcoming appointment under this name and number. Tell the caller that, "
            "and ask if they'd like to book one (if yes, call start_booking). If they're sure "
            "they have one, offer to take a message for the clinic team (call start_message)."
        )
    conv.state.selected_appointment_id = listed[0]["id"]
    if len(listed) == 1:
        return ""
    others = "; ".join(describe(conv, a) for a in listed[1:])
    return (
        f"The caller has {len(listed)} upcoming appointments. The question below is about the "
        f"soonest; mention they also have {others}. If they mean another one, call "
        "choose_appointment with its date."
    )


def found_from(conv) -> str:
    """How the caller was found, said once so they know why they weren't asked."""
    if idnv.state(conv).get("method") == "caller_id":
        return "Say you've found their record from the number they're calling from. "
    return ""


def choose(conv, appointment_date: str) -> dict | None:
    day = parse_date(conv, appointment_date)
    matches = [a for a in upcoming(conv) if day and a["date"] == day.isoformat()]
    if len(matches) == 1:
        conv.state.selected_appointment_id = matches[0]["id"]
        return matches[0]
    return None


# --- Call state -------------------------------------------------------------


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {idnv.state_line(conv)}",
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
