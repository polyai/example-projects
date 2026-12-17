"""Appointments: services, meeting formats, slots, the October rule and the booking question.
Shared by start_appointment and the Book Appointment flow's tools.

Booking rules, all in code:
- Three services. A tax return meeting (individual returns) is in the office or by video; a
  business consult (businesses, bookkeeping, payroll) and a notice review (IRS or state
  letters) are in the office, by video or by phone.
- Meeting times are 9am, 10:30am, 1pm, 2:30pm and 4pm, Monday to Friday, from the next business
  day and up to three weeks ahead. Two free slots are offered at a time.
- The October rule, only when policy_new_client_cutoff_days is set: from that many days before
  EXTENDED_DEADLINE until it, a new client's tax return meeting is no earlier than the second
  business day after the extended deadline. It never applies to business consults, notice
  reviews or existing clients.
- With Cal.com attached (pre-release and live): when the firm has several event types the
  caller chooses one before times are offered, only times Cal.com has free are offered, and the
  caller's email is asked for last.
- Before anything is booked the caller hears one question naming the meeting, the day
  and time, the format and any number they gave. A new booking on this call replaces the
  earlier one.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, connectors_calendar, dates, idnv

SERVICES = {
    "tax_return_meeting": {
        "label": "tax return meeting",
        "formats": ("in_office", "video"),
        "checklist": "individual",
    },
    "business_consult": {
        "label": "business consult",
        "formats": ("in_office", "video", "phone"),
        "checklist": "business",
    },
    "notice_review": {
        "label": "notice review",
        "formats": ("in_office", "video", "phone"),
        "checklist": "notice",
    },
}
FORMAT_WORDS = {"in_office": "in the office", "video": "by video", "phone": "by phone"}
TIMES = [(9, 0), (10, 30), (13, 0), (14, 30), (16, 0)]  # meeting start times
BUSINESS_DAYS = (0, 1, 2, 3, 4)  # Monday to Friday
DAYS_AHEAD = 21
MAX_UNCLEAR_PHONE = 3
MAX_UNCLEAR_EMAIL = 3
MAX_UNCLEAR_TYPE = 3
NO_EMAIL = "none"
# The format check only: the model spells the address (update_appointment's email parameter).
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)
# TEMPLATE: update yearly. The IRS extended deadline; the firm's cutoff before it is
# policy_new_client_cutoff_days (october_rule_start).
EXTENDED_DEADLINE = date(2026, 10, 15)
KEY = "appointment"
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call book_appointment with "
    "caller_confirmed='true'."
)
STATUSES = ("new", "existing")


@func_description("[UTIL] Appointment helpers, not callable directly")
def appointments(conv: Conversation):
    return "Appointment helpers module."


def new_request() -> dict:
    return {
        "service": "",
        "client_status": "",
        "format": "",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "preferred_day": "",
        "time_of_day": "",
        "offered": [],
        "chosen": None,
        "booked": None,
        "booked_ref": "",
        "fee_said": False,
        "email": "",
        "email_unclear": 0,
        "no_email": False,
        "email_needed": False,
        # Cal.com event types to choose from (several visible, no calcom_event_type_id) and the
        # one chosen, as {"id", "title", "minutes"}.
        "types": [],
        "type": None,
        "type_unclear": 0,
        "calendar_down": False,
    }


def request(conv) -> dict:
    """The booking request. `email_needed`: Cal.com books this call, so the caller's email is
    asked for (its confirmation goes there); never on test calls or without Cal.com."""
    req = conv.state.appointment
    req = {**new_request(), **req} if isinstance(req, dict) else new_request()
    req["email_needed"] = api_client.calendar_attached(conv)
    return req


def save(conv, req: dict) -> None:
    conv.state.appointment = req


def clean(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if dates.blank(text) else text


def one_of(value, allowed) -> str | None:
    """The value when it is exactly one of `allowed` (any case), "" when empty, None otherwise."""
    text = clean(value).lower()
    if not text:
        return ""
    return text if text in allowed else None


def must_be(name: str, allowed) -> str:
    return (
        f"{name} must be one of: {', '.join(allowed)} (or empty). Work out which one the caller "
        "means, or ask them, then call again."
    )


def norm_service(value) -> str | None:
    return one_of(value, SERVICES)


def norm_status(value) -> str | None:
    return one_of(value, STATUSES)


def norm_format(value) -> str | None:
    return one_of(value, FORMAT_WORDS)


def take_name(req: dict, name) -> None:
    said = clean(name)
    if said:
        req["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in said.split()
        )


def take_phone(conv, req: dict, phone_number, tool: str) -> str:
    """Store a number the caller gave. Returns a retry line ('attempt N of M') for an unusable
    number, "" otherwise; the caller's own number is used when they give none."""
    # Empty: the number they're calling from is used, or asked for. The validator decides the
    # rest.
    said = clean(phone_number)
    if said and not idnv.digits_of(said):
        return (
            "phone_number must be the digits the caller said, e.g. '6145550126' (or empty for "
            f"the number they're calling from). Call {tool} again with the digits."
        )
    if said:
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_from_caller_id"] = digits, False
            return ""
        req["phone_unclear"] += 1
        return (
            f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask for "
            f"the full number, including the area code. Then call {tool} again with "
            "whatever they say, even if it's the same."
        )
    calling = conv.state.caller_phone or ""
    if not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_from_caller_id"] = calling, True
    return ""


# --- Days and slots ------------------------------------------------------------------------


def move_change_refused(req: dict, email="", type_value="") -> str:
    """A booked meeting keeps its email and meeting type when it moves (Cal.com's reschedule
    only changes the time). Returns the instruction when the model passed a different one,
    "" otherwise."""
    if not req["booked"]:
        return ""
    text = re.sub(r"\s+", "", str(email or "")).strip(".,").lower()
    new_email = bool(text) and not dates.blank(text) and text != (req["email"] or "")
    new_type = False
    if req["types"] and not dates.blank(type_value) and str(type_value or "").strip():
        trial = dict(req, type_unclear=0)
        new_type = bool(take_type(trial, type_value)) or trial["type"] != req["type"]
    if not (new_email or new_type):
        return ""
    what = "email" if new_email and not new_type else "meeting type"
    if new_email and new_type:
        what = "email or meeting type"
    return (
        f"MOVE ONLY: the meeting that's being moved keeps its {what}; a move only changes the "
        "time. Tell the caller that, then offer to cancel it and book a new one, or to take a "
        "message for the office. Don't read a new email back."
    )


def take_email(req: dict, email) -> str:
    """Store the email the model passed, written as an address. 'none' when the caller has or
    gives none. Returns a retry line ('attempt N of M') when it isn't an address, "" otherwise;
    an empty value changes nothing. The model does the spelling; this only checks the format."""
    text = re.sub(r"\s+", "", str(email or "")).strip(".,").lower()
    if text == NO_EMAIL:
        req["no_email"] = True
        return ""
    if dates.blank(text):
        return ""
    if _EMAIL.match(text):
        req["email"], req["no_email"] = text, False
        return ""
    req["email_unclear"] += 1
    return (
        f"NOT A FULL EMAIL ADDRESS (attempt {req['email_unclear']} of {MAX_UNCLEAR_EMAIL}): ask "
        "them to spell it, the part before the @ first. Then call update_appointment again "
        "with it written as an address, even if it's the same."
    )


def email_not_captured(req: dict) -> bool:
    """Cal.com needs an email and this call won't get one: book nothing."""
    return (
        req["email_needed"]
        and not req["email"]
        and (req["no_email"] or req["email_unclear"] >= MAX_UNCLEAR_EMAIL)
    )


def say_email(address: str) -> str:
    """'sam.rivera@gmail.com' as said: 'sam dot rivera at gmail dot com', never letter by
    letter."""
    words = {
        "@": " at ",
        ".": " dot ",
        "_": " underscore ",
        "-": " dash ",
        "+": " plus ",
    }
    return "".join(words.get(ch, ch) for ch in address).strip()


def say_type(option: dict) -> str:
    """'a 30 min meeting', with its length added when the title doesn't give it."""
    title = option["title"] or "meeting"
    minutes = option.get("minutes")
    if minutes and str(minutes) not in title:
        title = f"{title} ({minutes} minutes)"
    return f"{'an' if title[0].lower() in 'aeiou' else 'a'} {title}"


def say_types(options: list[dict]) -> str:
    """'a 15 min meeting or a 30 min meeting'."""
    said = [say_type(o) for o in options]
    return said[0] if len(said) == 1 else f"{', '.join(said[:-1])} or {said[-1]}"


def take_type(req: dict, value) -> str:
    """Store the meeting type the caller chose, from the title the model passed (matched
    case-insensitively against the titles, or by its length in minutes). Returns a retry line
    when it matches none or several, "" otherwise; ignored when there is nothing to choose.
    A new type clears the offered times: Cal.com's free times depend on it."""
    text = " ".join(str(value or "").lower().split())
    options = req["types"]
    if not options or not text or dates.blank(text):
        return ""
    found = [o for o in options if o["title"].lower() == text]
    if not found:
        found = [
            o for o in options if o["title"].lower() and o["title"].lower() in text
        ]
    if not found:
        numbers = set(re.findall(r"\d+", text))
        found = [
            o for o in options if o.get("minutes") and str(o["minutes"]) in numbers
        ]
    if len(found) == 1:
        if found[0] != req["type"]:
            req["type"], req["offered"], req["chosen"] = found[0], [], None
        return ""
    req["type_unclear"] += 1
    return (
        f"NOT ONE OF THE OPTIONS (attempt {req['type_unclear']} of {MAX_UNCLEAR_TYPE}): ask "
        f"which they'd like: {say_types(options)}. Then call find_appointment_slots with "
        "meeting_type set to the one they choose."
    )


def type_not_captured(req: dict) -> bool:
    return not req["type"] and req["type_unclear"] >= MAX_UNCLEAR_TYPE


def type_id(req: dict) -> int | None:
    return req["type"]["id"] if req["type"] else None


def load_types(conv, req: dict) -> bool:
    """With Cal.com, look up once per call whether the caller has an event type to choose.
    False when Cal.com couldn't say (the caller is then put through: calendar_down)."""
    if not req["email_needed"] or req["type"] or req["types"]:
        return True
    try:
        req["types"] = api_client.event_type_choices(conv)
    except connectors_calendar.CalendarError:
        return False
    return True


def calendar_down(conv, req: dict):
    """Cal.com couldn't check or book: book nothing and put the caller through."""
    req["offered"], req["chosen"], req["calendar_down"] = [], None, True
    save(conv, req)
    from functions.handoff import cant_finish

    return cant_finish(conv, "API_ERROR", "I can't check the calendar just now")


def take_when(conv, req: dict, day_value, time_value="", soonest: bool = False) -> str:
    """Save the day (YYYY-MM-DD) and time of day the model passed. `soonest` clears the day.
    Returns an error naming what to pass, "" otherwise. Nothing is saved on an error."""
    tod = dates.time_of_day(time_value) if clean(time_value) else ""
    if tod is None:
        return (
            "time_of_day must be one of: morning, afternoon, evening, any (or empty). Work out "
            "which the caller means, then call again."
        )
    day = None
    if clean(day_value):
        day, error = dates.check_day(conv, clean(day_value))
        if error:
            return error
    if soonest:
        req["preferred_day"] = ""
    elif day:
        req["preferred_day"] = day.isoformat()
    if tod:
        req["time_of_day"] = "" if tod == "any" else tod
    return ""


def is_business_day(day: date) -> bool:
    return day.weekday() in BUSINESS_DAYS


def add_business_days(day: date, n: int) -> date:
    while n > 0:
        day += timedelta(days=1)
        if is_business_day(day):
            n -= 1
    return day


def october_rule_start(conv) -> date | None:
    """The first day new clients' returns aren't booked before the extended deadline:
    policy_new_client_cutoff_days before it. None when blank, 0 or unreadable (logged): no
    October rule."""
    raw = dates.attr(conv, "policy_new_client_cutoff_days")
    found = re.search(r"\d+", raw)
    if raw and not found:
        conv.log.warning(
            "Unreadable policy_new_client_cutoff_days; no October rule", value=raw
        )
    days = int(found.group(0)) if found else 0
    return EXTENDED_DEADLINE - timedelta(days=days) if days else None


def october_rule(conv, req: dict) -> bool:
    """A new client's tax return meeting while the October rule is in force."""
    start = october_rule_start(conv)
    return (
        start is not None
        and req["service"] == "tax_return_meeting"
        and req["client_status"] == "new"
        and start <= dates.today(conv) <= EXTENDED_DEADLINE
    )


def october_rule_spoken(conv) -> str:
    """The October rule for the topic, or that there's none to hand."""
    start = october_rule_start(conv)
    if start is None:
        return (
            "You don't have a cutoff for new clients' returns to hand: answer only from what you "
            "know about the firm."
        )
    first = add_business_days(EXTENDED_DEADLINE, 2)
    return (
        f"From {say_day(conv, start)} until {say_day(conv, EXTENDED_DEADLINE)}, we can't file a "
        f"new client's return by {say_day(conv, EXTENDED_DEADLINE)}, and the earliest meeting "
        f"for a new client's tax return is {say_day(conv, first)}. This applies only to a new "
        "client's individual tax return meeting; business consults, notice reviews and existing "
        "clients book as normal."
    )


def october_line(conv) -> str:
    first = add_business_days(EXTENDED_DEADLINE, 2)
    return (
        f"We can't file a new client's return by {say_day(conv, EXTENDED_DEADLINE)}, and "
        f"the earliest meeting is {say_day(conv, first)}."
    )


def earliest(conv, req: dict) -> date:
    first = add_business_days(dates.today(conv), 1)
    if october_rule(conv, req):
        first = max(first, add_business_days(EXTENDED_DEADLINE, 2))
    return first


def say_time(index: int) -> str:
    h, m = TIMES[index]
    suffix = "am" if h < 12 else "pm"
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''}{suffix}"


def say_day(conv, day: date) -> str:
    """'Thursday, October 15th'; 'today, ...' or 'tomorrow, ...' when it is."""
    text = dates.say_date(conv, day)
    t = dates.today(conv)
    if day == t:
        return f"today, {text}"
    if day == t + timedelta(days=1):
        return f"tomorrow, {text}"
    return text


def say_slot(conv, slot: dict) -> str:
    """'Monday, November 2nd at 9am'; 'tomorrow, ...' for tomorrow."""
    return f"{say_day(conv, date.fromisoformat(slot['date']))} at {say_time(slot['index'])}"


def with_ids(conv, slots: list[dict]) -> str:
    """'Monday, November 2nd at 9am (id 2026-11-02T09:00) or ...' for the model."""
    return " or ".join(f"{say_slot(conv, s)} (id {slot_id(s)})" for s in slots)


def slot_id(slot: dict) -> str:
    h, m = TIMES[slot["index"]]
    return f"{slot['date']}T{h:02d}:{m:02d}"


def free_slots(conv, req: dict, start: date, last: date) -> list[dict]:
    """The free times from `start` to `last`: with Cal.com attached, those it has free (it
    raises CalendarError when it can't say); otherwise the mock calendar's."""
    calendar = api_client.free_starts(conv, start, last, type_id(req))
    out = []
    day = start
    while day <= last:
        if is_business_day(day):
            for i, (h, _m) in enumerate(TIMES):
                if req["time_of_day"] == "morning" and h >= 12:
                    continue
                if req["time_of_day"] == "afternoon" and h < 12:
                    continue
                if req["time_of_day"] == "evening" and h < 16:
                    continue
                if calendar is not None:
                    free = (day.isoformat(), f"{h:02d}:{_m:02d}") in calendar
                else:
                    free = not api_client.slot_taken(conv, day, i)
                if free:
                    out.append({"date": day.isoformat(), "index": i})
        day += timedelta(days=1)
    return out


def find_slots(
    conv, req: dict, after: list[dict] | None = None
) -> tuple[list[dict], str]:
    """Two free slots from the day asked for (or the earliest allowed), skipping any already
    turned down. Returns the slots and a note to say first when the day asked for has nothing
    free or isn't allowed."""
    first = earliest(conv, req)
    last = dates.today(conv) + timedelta(days=DAYS_AHEAD)
    note = ""
    start = first
    if req["preferred_day"]:
        wanted = date.fromisoformat(req["preferred_day"])
        if wanted < first:
            if october_rule(conv, req):
                note = f"{october_line(conv)} "
            else:
                note = f"The earliest we can book is {say_day(conv, first)}. "
        elif wanted > last:
            note = (
                f"We book up to three weeks ahead, until {say_day(conv, last)}; these are "
                "the latest we have. "
            )
            start = last - timedelta(days=6)
        elif not is_business_day(wanted):
            note = "Meetings are on weekdays only. "
            start = wanted
        else:
            start = wanted
    elif october_rule(conv, req):
        note = f"{october_line(conv)} "
    skip = {(s["date"], s["index"]) for s in after or []}
    slots = [
        s
        for s in free_slots(conv, req, start, last)
        if (s["date"], s["index"]) not in skip
    ]
    if not slots and req["time_of_day"]:
        tod = req["time_of_day"]
        req["time_of_day"] = ""
        slots = [
            s
            for s in free_slots(conv, req, start, last)
            if (s["date"], s["index"]) not in skip
        ]
        note += f"There are no {tod} times free; these are the nearest. "
    elif (
        req["preferred_day"]
        and not note
        and slots
        and slots[0]["date"] != req["preferred_day"]
    ):
        tod = f" in the {req['time_of_day']}" if req["time_of_day"] else ""
        when = say_day(conv, date.fromisoformat(req["preferred_day"]))
        note = f"Nothing is free on {when}{tod}; these are the next. "
    return slots[:2], note


def pick(req: dict, choice) -> dict | None:
    """The offered slot whose id (YYYY-MM-DDTHH:MM) is exactly `choice`, or None."""
    wanted = clean(choice)
    return next((s for s in req["offered"] or [] if slot_id(s) == wanted), None)


# --- What's needed, the question and the state -----------------------------------------------


def label(req: dict) -> str:
    return (
        SERVICES[req["service"]]["label"] if req["service"] in SERVICES else "meeting"
    )


def contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


def missing(req: dict) -> str:
    """The next thing to ask, or "" when the question can be asked."""
    if not req["service"]:
        return "service"
    if not req["client_status"]:
        return "client status"
    if req["types"] and not req["type"]:
        return "meeting type"
    if not req["chosen"]:
        return "slot"
    if not req["name"]:
        return "name"
    if not req["phone"]:
        return "number"
    if not req["format"]:
        return "format"
    if req["email_needed"] and not req["email"]:
        return "email"
    return ""


def formats_words(service: str) -> str:
    words = [FORMAT_WORDS[f] for f in SERVICES[service]["formats"]]
    return (
        ", ".join(words[:-1]) + " or " + words[-1]
        if len(words) > 2
        else " or ".join(words)
    )


def question(conv, req: dict, with_number: bool = True, with_email: bool = True) -> str:
    """'Shall I book your business consult for Monday, November 2nd at 9am by video, on six one
    four, five five five, zero one four two', then with Cal.com ', with the confirmation to sam
    dot rivera at gmail dot com'."""
    when = say_slot(conv, req["chosen"])
    how = FORMAT_WORDS[req["format"]]
    if req["booked"]:
        q = f"Shall I move your {label(req)} to {when} {how}"
    else:
        kind = f", as {say_type(req['type'])}," if req["type"] else ""
        q = f"Shall I book your {label(req)}{kind} for {when} {how}"
    number = contact(req) if with_number else ""
    q = f"{q}, on {number}" if number else q
    email = (
        say_email(req["email"])
        if with_email and req["email_needed"] and req["email"]
        else ""
    )
    return f"{q}, with the confirmation to {email}" if email else q


def fields(conv, req: dict) -> list[tuple[str, str]]:
    return [
        ("service", req["service"]),
        ("slot", say_slot(conv, req["chosen"]) if req["chosen"] else ""),
        ("format", req["format"]),
        ("number", contact(req)),
        ("name", req["name"]),
        (
            "email",
            say_email(req["email"]) if req["email_needed"] and req["email"] else "",
        ),
        ("meeting type", say_type(req["type"]) if req["type"] else ""),
    ]


def gap_line(conv, req: dict, gap: str) -> str:
    if gap == "service":
        return (
            "Ask in one short question what the meeting is for (their own tax return, their "
            "business, or a letter from the IRS or the state), then call update_appointment with it."
        )
    if gap == "client status":
        return (
            "Ask once whether they've worked with us before, then call update_appointment with "
            "client_status."
        )
    if gap == "meeting type":
        return (
            f"Ask which kind of meeting they'd like: {say_types(req['types'])}. Then call "
            "find_appointment_slots with meeting_type set to the one they choose."
        )
    if gap == "email":
        return (
            "Ask for their email address, for the booking confirmation, then call "
            "update_appointment with it written as an address. If they have none or won't give "
            "one, pass 'none'."
        )
    if gap == "slot":
        if req["offered"]:
            return (
                "Wait for their pick, then call find_appointment_slots with chosen_time set to "
                "that slot's id. If neither suits, call it with the day or time they want."
            )
        return "Call find_appointment_slots to get two times to offer."
    if gap in ("name", "number"):
        what = "full name" if gap == "name" else "best number to reach them"
        return f"Ask only for their {what}, then call update_appointment with it."
    return (
        f"Ask whether they'd like to meet {formats_words(req['service'])}. Then call "
        "update_appointment with it."
    )


def state(conv, req: dict | None = None) -> str:
    req = req or request(conv)
    number = (
        "the number they're calling from"
        if req["phone_from_caller_id"]
        else contact(req)
    )
    lines = [
        f"Task: booking a {label(req) if req['service'] else 'meeting (service not known yet)'}",
        "Client: " + (req["client_status"] or "not asked yet"),
        "Offered: " + (with_ids(conv, req["offered"]) or "nothing yet"),
        "Chosen: " + (say_slot(conv, req["chosen"]) if req["chosen"] else "not yet"),
        "Name: " + (req["name"] or "not given"),
        "Number: " + (number or "not given"),
        "Meeting: " + (FORMAT_WORDS.get(req["format"], "") or "not given"),
        "Booked: " + (say_slot(conv, req["booked"]) if req["booked"] else "no"),
    ]
    if req["email_needed"]:
        lines.append("Email: " + (say_email(req["email"]) or "not given"))
    if req["type"]:
        lines.append("Meeting type: " + say_type(req["type"]))
    gap = missing(req)
    if req["booked"] and not req["chosen"]:
        nxt = "Booked. Offer the document checklist by email (start_checklist) if not done yet."
    elif gap:
        nxt = gap_line(conv, req, gap)
    else:
        nxt = (
            "Wait for the answer to the booking question. A yes or an acknowledgement ('okay', 'sure') is a "
            "yes: call book_appointment with caller_confirmed='true'. A hedge or a question back: "
            "answer or wait, then call book_appointment with caller_confirmed='false' and ask the "
            "question it gives."
        )
    return confirm.call_state(lines, nxt)


def offer_line(conv, req: dict, note: str = "") -> str:
    """Offer the two slots in one sentence, with who the meeting is with and the fee the first
    time."""
    said = " or ".join(say_slot(conv, s) for s in req["offered"])
    extra = ""
    if not req["fee_said"]:
        req["fee_said"] = True
        team = dates.attr(conv, "team_info")
        info = dates.attr(conv, "policy_meeting_fees")
        if team:
            extra += (
                f' Say who the {label(req)} is with, by first name, from this: "{team}"'
            )
        if info:
            extra += (
                f" If this gives a fee for a {label(req)}, say it once, briefly, before you book: "
                f'"{info}"'
            )
    first = f'Say first, plainly, in these words: "{note.strip()}" ' if note else ""
    return (
        f"{first}Offer these times in one sentence: {said}.{extra} Ask which suits. When they "
        "pick one, call find_appointment_slots with chosen_time set to its id "
        f"({' or '.join(slot_id(s) for s in req['offered'])}); if neither suits, call it with "
        "the day or time they want. Never offer a time the tool hasn't given you."
    )


def offer(conv, req: dict, lead: str = "") -> str:
    """Find and offer two slots, or say there are none. When Cal.com can't say what is free it
    returns the transfer (calendar_down)."""
    try:
        slots, note = find_slots(conv, req)
    except connectors_calendar.CalendarError:
        return calendar_down(conv, req)
    lead = f"{lead} " if lead else ""
    if not slots:
        req["offered"] = []
        save(conv, req)
        return (
            f"{lead}There are no free times in the next three weeks. Say so, and offer to take a "
            f"message for the office (start_message). Book nothing.\n\n{state(conv, req)}"
        )
    req["offered"], req["chosen"] = slots, None
    line = offer_line(conv, req, note)
    save(conv, req)
    return f"{lead}{line}\n\n{state(conv, req)}"


def next_step(conv, req: dict, lead: str = "") -> str:
    """Save the request, then offer times, ask for what's missing, or ask the booking question.
    When Cal.com can't be checked it returns the transfer (calendar_down)."""
    req["calendar_down"] = False
    req["email_needed"] = api_client.calendar_attached(conv)
    gap = missing(req)
    if gap == "slot" and not load_types(conv, req):
        return calendar_down(conv, req)
    gap = missing(req)
    if gap == "slot" and not req["offered"]:
        return offer(conv, req, lead)
    lead = f"{lead} " if lead else ""
    save(conv, req)
    if gap:
        return f"{lead}Saved. Still needed: {gap}. {gap_line(conv, req, gap)}\n\n{state(conv, req)}"
    changed, mode = confirm.readback_changes(conv, KEY, fields(conv, req))
    spoken = (
        f"I've got your name as {req['name']}."
        if mode == "changes" and "name" in changed
        else ""
    )
    with_number = mode == "full" or "number" in changed
    with_email = mode == "full" or "email" in changed
    return confirm.ask_yes_no(
        conv,
        question(conv, req, with_number, with_email),
        f"NOT BOOKED YET. {lead}{ON_YES}\n\n{state(conv, req)}",
        spoken,
    )


def checklist_for(req: dict) -> str:
    return SERVICES[req["service"]]["checklist"] if req["service"] in SERVICES else ""
