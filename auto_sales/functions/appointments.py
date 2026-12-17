"""Test drives and trade-in appraisals: free times, the yes-or-no question and the call state.

Visits start on the hour and half hour while the dealership is open, from an hour from now up
to policy_booking_horizon_days ahead; the last one starts an hour before closing (functions/cars.py). With blank
hours the calendar uses hours.DEFAULT_VISIT_HOURS, never spoken. The caller hears two free
times at once and picks one; the visit is booked on a clear yes to one question naming it.
"""

from datetime import date, datetime, time, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, cars, confirm, contact, dates, hours, policy

READBACK_KEY = "appointment"
TYPES = ("test_drive", "trade_in_appraisal")
ON_YES = (
    "When they agree, call book_appointment with caller_confirmed='true' and the same slot_date "
    "and slot_time."
)


@func_description("[UTIL] Appointment helpers, not callable directly")
def appointments(conv: Conversation):
    return "Appointment helpers module."


def type_key(value) -> str:
    """One of TYPES (case-insensitive exact match); '' for anything else."""
    text = str(value or "").strip().lower()
    return text if text in TYPES else ""


def fresh() -> dict:
    return {"kind": "", "stock": "", "trade_in": "", "offered": [], "slot": "", "ref": "",
            **contact.fresh()}  # fmt: skip


def request(conv) -> dict:
    appt = conv.state.appointment
    return {**fresh(), **appt} if isinstance(appt, dict) else fresh()


def save(conv, appt: dict) -> None:
    conv.state.appointment = appt


def window(conv) -> tuple[date, date]:
    t = dates.today(conv)
    return t, t + timedelta(days=policy.booking_horizon_days(conv))


def free_slots(conv, first: date, last: date) -> list[str]:
    """Every free start between the two days, as 'YYYY-MM-DDTHH:MM'."""
    earliest = dates.now(conv) + timedelta(minutes=cars.VISIT_LEAD_MINUTES)
    step = cars.VISIT_STEP_MINUTES
    slots = []
    d = first
    while d <= last:
        for open_min, close_min in hours.visit_shifts_on(conv, d):
            start = -(-open_min // step) * step
            while (
                start + cars.VISIT_LAST_START_BEFORE_CLOSE <= close_min
                and start < 24 * 60
            ):
                moment = datetime.combine(d, datetime.min.time()) + timedelta(
                    minutes=start
                )
                slot = moment.strftime("%Y-%m-%dT%H:%M")
                if moment >= earliest and api_client.slot_free(conv, slot):
                    slots.append(slot)
                start += step
        d += timedelta(days=1)
    return sorted(set(slots))


def say_day(conv, slot: str) -> str:
    """'today' or 'Thursday, November 5th': always with the month past today, so a weekday
    and a day number alone can't be taken for another month."""
    day = dates.iso(slot[:10])
    return "today" if day == dates.today(conv) else dates.say_date(conv, day)


def say_slot(conv, slot: str) -> str:
    """'today at 4pm' or 'Thursday, November 5th at 2pm'."""
    return f"{say_day(conv, slot)} at {hours.say_time(slot[11:16])}"


def say_offer(conv, slots: list[str]) -> str:
    """'Thursday, November 5th at 2pm or 3pm', or two days in full."""
    if len(slots) == 2 and slots[0][:10] == slots[1][:10]:
        return f"{say_slot(conv, slots[0])} or {hours.say_time(slots[1][11:16])}"
    return " or ".join(say_slot(conv, s) for s in slots)


def slot_time(slot: str) -> time:
    """The start time of a 'YYYY-MM-DDTHH:MM' slot."""
    return time.fromisoformat(slot[11:16])


def matches(slot: str, part: str) -> bool:
    """Whether the slot is in the time of day (one of dates.TIMES_OF_DAY) the model passed."""
    hhmm = slot[11:16]
    if part == "morning":
        return hhmm < "12:00"
    if part == "afternoon":
        return "12:00" < hhmm < "17:00"  # noon isn't the afternoon
    if part == "evening":
        return hhmm >= "17:00"
    return True


def _minutes(at: time) -> int:
    return at.hour * 60 + at.minute


def pick(
    conv, day: date | None, part: str = "any", wanted: time | None = None
) -> list[str]:
    """Two times to offer: the first free one on the day asked for (at the time asked for, or
    in the time of day asked for, else any time that day), then the next one at least an hour
    later; with nothing that day, the nearest days."""
    first, last = window(conv)
    slots = free_slots(conv, first, last)
    start = day.isoformat() if day else first.isoformat()
    ordered = [s for s in slots if s >= start]
    on_day = [s for s in ordered if s.startswith(start)] if day else []
    if wanted is not None:
        # A time asked for: the nearest free time that day, then the next an hour on.
        on_day.sort(key=lambda s: (abs(_minutes(slot_time(s)) - _minutes(wanted)), s))
        part = "any"
    ranked = [s for s in on_day if matches(s, part)]
    ranked += [s for s in on_day if s not in ranked]
    ranked += [s for s in ordered if s not in ranked and matches(s, part)]
    ranked += [s for s in ordered if s not in ranked]
    if not ranked:
        return []
    one = ranked[0]
    later = datetime.fromisoformat(one) + timedelta(minutes=60)
    two = next((s for s in ranked[1:] if datetime.fromisoformat(s) >= later), "")
    two = two or next((s for s in ranked[1:]), "")
    return sorted(s for s in (one, two) if s)


def match_slot(appt: dict, slot_date, slot_time_value) -> str:
    """The offered slot the caller picked, from the YYYY-MM-DD and HH:MM the model passed. A
    time alone matches when only one of the last two offers has it. '' when it matches no
    offer or a value isn't in that form."""
    day = dates.iso(slot_date)
    wanted = dates.hhmm(slot_time_value)
    if day is None and wanted is None:
        return ""
    hits = [
        s
        for s in appt["offered"]
        if (day is None or s[:10] == day.isoformat())
        and (wanted is None or slot_time(s) == wanted)
    ]
    if day is None:
        hits = [s for s in hits if s in appt["offered"][-2:]]
    return hits[0] if len(hits) == 1 else ""


def car(conv, appt: dict) -> dict | None:
    return cars.find(conv, appt["stock"]) if appt["stock"] else None


def what(conv, appt: dict) -> str:
    """'a test drive of stock two four five two', 'a trade-in appraisal'."""
    if appt["kind"] == "trade_in_appraisal":
        return "a trade-in appraisal"
    picked = car(conv, appt)
    drive = f"a test drive of {cars.say_stock(picked)}" if picked else "a test drive"
    return drive + (", with a trade-in appraisal" if appt["trade_in"] else "")


def missing(conv, appt: dict) -> str:
    if appt["kind"] == "test_drive" and not appt["stock"]:
        return "which car they'd like to drive (its stock number, or the kind of car and budget)"
    if appt["kind"] == "trade_in_appraisal" and not appt["trade_in"]:
        return "the year, make, model and rough miles of the car they're trading in"
    if not appt["offered"]:
        return "which day suits them"
    if not appt["slot"]:
        return "which of the offered times they'd like"
    if not appt["name"]:
        return "their name"
    if not appt["phone"]:
        return contact.ask_number(conv)
    return ""


def question(conv, appt: dict) -> str:
    """'Shall I book a test drive of stock two four five two for Thursday, November 5th at 2pm,
    on ...'. A test drive with a trade-in leaves the stock number out, to stay short."""
    if appt["kind"] == "test_drive" and appt["trade_in"]:
        item = "your test drive and trade-in appraisal"
    else:
        item = what(conv, appt)
    return f"Shall I book {item} for {say_slot(conv, appt['slot'])}{contact.on_number(appt)}"


def fields(conv, appt: dict) -> list[tuple[str, str]]:
    return [
        ("visit", what(conv, appt)),
        ("slot", appt["slot"]),
        ("contact", contact.say_contact(appt)),
        ("name", appt["name"]),
    ]


def state(conv) -> str:
    appt = request(conv)
    gap = missing(conv, appt)
    if appt["ref"]:
        nxt = "It's booked. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call the matching tool with it."
    else:
        nxt = (
            "Wait for the caller's answer to booking it, then call book_appointment with "
            "caller_confirmed set from it."
        )
    lines = [
        f"Task: {what(conv, appt) if appt['kind'] else 'a visit'}",
        f"Trade-in: {appt['trade_in']}" if appt["trade_in"] else "",
        "Offered: " + (say_offer(conv, appt["offered"][-2:]) or "nothing yet"),
        "Picked: "
        + (
            f"{say_slot(conv, appt['slot'])} (slot_date {appt['slot'][:10]}, slot_time "
            f"{appt['slot'][11:16]})"
            if appt["slot"]
            else "not yet"
        ),  # fmt: skip
        "Name: " + (appt["name"] or "not given"),
        "Phone: " + (contact.say_contact(appt) or "not given"),
        f"Booked ({appt['ref']})" if appt["ref"] else "",
    ]
    return confirm.call_state(lines, nxt)


def next_or_question(conv, appt: dict) -> str:
    save(conv, appt)
    gap = missing(conv, appt)
    if gap:
        return f"Saved. Ask for {gap}.\n\n{state(conv)}"
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, appt))
    extra = changed.get("name", "") if mode == "changes" else ""
    ask = confirm.ask_yes_no(question(conv, appt), extra)
    return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{state(conv)}"


def done_line(conv, appt: dict) -> str:
    """What the caller hears once it's booked, with what to bring (policy_*; blank says nothing)."""
    when = say_slot(conv, appt["slot"])
    drive_bring = policy.test_drive_bring(conv)
    trade_bring = policy.appraisal_bring(conv)
    if appt["kind"] == "trade_in_appraisal":
        parts = [
            f"Done, your trade-in appraisal is booked for {when}.",
            f"Please bring {trade_bring}." if trade_bring else "",
        ]
    else:
        picked = car(conv, appt)
        stock = cars.say_stock(picked) if picked else "the car"
        same_visit = (
            ", with a trade-in appraisal in the same visit" if appt["trade_in"] else ""
        )
        bring = [drive_bring] + ([trade_bring] if appt["trade_in"] else [])
        bring = [b for b in bring if b]
        parts = [
            f"Done, your test drive of {stock} is booked for {when}{same_visit}.",
            f"Please bring {', and '.join(bring)}." if bring else "",
            "The booking doesn't hold the car.",
        ]
    return " ".join(p for p in parts if p)
