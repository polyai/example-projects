"""Consultations: practice areas, meeting formats, slots, the conflict check and the booking
question. Shared by start_consultation and the Book Consultation flow's tools.

Booking rules, all in code:
- Three practice areas. Immigration meets by phone, video or in person and never needs another
  party's name; family and employment meet in person or by video and need the other party's
  name for the conflict check (or 'declined'). Anything else isn't handled: the caller gets the
  state bar referral line and nothing is booked.
- Consultation times are 9am, 10:30am, 1pm, 2:30pm and 4pm, Monday to Friday, from tomorrow and
  up to three weeks ahead.
- The details come first: the name and number in one question, then the format and any
  conflict-check name, and with Cal.com attached (pre-release and live) the caller's email and,
  when the firm has several event types, which one. Then the soonest free time (or the first on the day the caller named) is
  offered as the one question, naming the consultation, the day and time, the format
  and any number they gave. With Cal.com attached, only times it has free are offered. A no offers the next free time. A new booking on this call replaces
  the earlier one.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, connectors_calendar, dates, idnv

AREAS = {
    "immigration": {"formats": ("phone", "video", "in_person"), "other_party": ""},
    "family": {
        "formats": ("in_person", "video"),
        "other_party": "the spouse or other parent",
    },
    "employment": {"formats": ("in_person", "video"), "other_party": "the employer"},
}
FORMAT_WORDS = {"phone": "by phone", "video": "by video", "in_person": "in person"}
TIMES = [(9, 0), (10, 30), (13, 0), (14, 30), (16, 0)]  # consultation start times
BUSINESS_DAYS = (0, 1, 2, 3, 4)  # Monday to Friday
DAYS_AHEAD = 21
MAX_UNCLEAR_PHONE = 3
MAX_UNCLEAR_EMAIL = 3
MAX_UNCLEAR_TYPE = 3
NO_EMAIL = "none"
# The format check only: the model spells the address (add_booking_details' email parameter).
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)
KEY = "consultation"
TEXT_KEY = "consultation_text"
SMS_TEMPLATE = "consultation_confirmation"  # config/sms_templates.yaml
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call book_consultation with "
    "caller_confirmed='true'."
)
REFERRAL = (
    "We don't book that kind of matter on this line. Your state bar's lawyer referral service "
    "can help you find a lawyer who handles it."
)
AREA_CHOICES = (
    "practice_area must be exactly 'immigration', 'family', 'employment' or 'other'"
)


@func_description("[UTIL] Consultation helpers, not callable directly")
def consults(conv: Conversation):
    return "Consultation helpers module."


def new_request() -> dict:
    return {
        "area": "",
        "matter": "",
        "other_party": "",
        "format": "",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "preferred_day": "",
        "time_of_day": "",
        "time_index": None,
        "rejected": [],
        "chosen": None,
        "booked": None,
        "booked_ref": "",
        "fee_said": False,
        "text": "",
        "text_offered": False,  # the text question was asked; one send uses it up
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
    """The consultation request. `email_needed`: Cal.com books this call, so the caller's email
    is asked for (its confirmation goes there); never on test calls or without Cal.com."""
    req = conv.state.consultation
    req = {**new_request(), **req} if isinstance(req, dict) else new_request()
    req["email_needed"] = api_client.calendar_attached(conv)
    return req


def save(conv, req: dict) -> None:
    conv.state.consultation = req


def clean(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if dates.blank(text) else text


def norm_area(value) -> str | None:
    """'immigration', 'family', 'employment', 'other' (a matter the firm doesn't handle), ""
    when not said, or None when the value isn't one of those."""
    v = clean(value).lower()
    if not v:
        return ""
    return v if v in AREAS or v == "other" else None


def norm_format(value) -> str:
    """'phone', 'video' or 'in_person' as the model passed it, else ""."""
    v = clean(value).lower()
    return v if v in FORMAT_WORDS else ""


def take_name(req: dict, name) -> None:
    said = clean(name)
    if said:
        req["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in said.split()
        )


def take_phone(conv, req: dict, phone_number) -> str:
    """Store a number the caller gave. Returns a retry line ('attempt N of M') for an unusable
    number, "" otherwise; the caller's own number is used when they give none."""
    if clean(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_from_caller_id"] = digits, False
            return ""
        req["phone_unclear"] += 1
        return (
            f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask for "
            "the full number, starting with the area code. Then call update_consultation "
            "again with whatever they say, even if it's the same."
        )
    calling = idnv.normalize_phone(conv.state.caller_phone or "")
    if not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_from_caller_id"] = calling, True
    return ""


def move_change_refused(req: dict, email, type_value) -> str:
    """A booked consultation keeps its email and kind when it moves (Cal.com's reschedule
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
    what = "email" if new_email and not new_type else "kind of consultation"
    if new_email and new_type:
        what = "email or kind of consultation"
    return (
        f"MOVE ONLY: the consultation that's being moved keeps its {what}; a move only "
        "changes the time. Tell the caller that, then offer to cancel it and book a new one, "
        "or to take a message for the firm. Don't read a new email back."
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
        "them to spell it, the part before the @ first. Then call add_booking_details again "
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
    title = option["title"] or "consultation"
    minutes = option.get("minutes")
    if minutes and str(minutes) not in title:
        title = f"{title} ({minutes} minutes)"
    return f"{'an' if title[0].lower() in 'aeiou' else 'a'} {title}"


def say_types(options: list[dict]) -> str:
    """'a 15 min meeting or a 30 min meeting'."""
    said = [say_type(o) for o in options]
    return said[0] if len(said) == 1 else f"{', '.join(said[:-1])} or {said[-1]}"


def take_type(req: dict, value) -> str:
    """Store the consultation type the caller chose, from the title the model passed (matched
    case-insensitively against the titles, or by its length in minutes). Returns a retry line
    when it matches none or several, "" otherwise; ignored when there is nothing to choose."""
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
        req["type"], req["chosen"] = found[0], None
        return ""
    req["type_unclear"] += 1
    return (
        f"NOT ONE OF THE OPTIONS (attempt {req['type_unclear']} of {MAX_UNCLEAR_TYPE}): ask "
        f"which they'd like: {say_types(options)}. Then call add_booking_details with "
        "consultation_type set to the one they choose."
    )


def type_not_captured(req: dict) -> bool:
    return not req["type"] and req["type_unclear"] >= MAX_UNCLEAR_TYPE


def type_id(req: dict) -> int | None:
    return req["type"]["id"] if req["type"] else None


def start_of(index: int) -> str:
    """The index-th consultation time as HH:MM."""
    h, m = TIMES[index]
    return f"{h:02d}:{m:02d}"


# --- Days and slots ------------------------------------------------------------------------


def take_when(conv, req: dict, day, time_of_day, exact_time, earliest=False) -> str:
    """Save the day and time the caller asked for, as the model passed them: a YYYY-MM-DD day
    (or earliest for the soonest), a part of the day or an HH:MM consultation time. Returns
    what to tell the model when a value can't be used (nothing is saved then), "" otherwise."""
    preferred = req["preferred_day"]
    if confirm.is_true(earliest):
        preferred = ""
    elif not dates.blank(day):
        wanted, error = dates.check_day(conv, day)
        if error:
            return error
        preferred = wanted.isoformat()
    part, index = req["time_of_day"], req["time_index"]
    if not dates.blank(exact_time):
        at = dates.hhmm(exact_time)
        if at is None:
            return dates.NOT_A_TIME
        if (at.hour, at.minute) not in TIMES:
            return (
                f"{dates.say_time(at)} isn't a consultation time. Say consultations start at "
                f"{all_times()}, and ask which suits. Then call again."
            )
        part, index = "", TIMES.index((at.hour, at.minute))
    elif not dates.blank(time_of_day):
        part = dates.time_of_day(time_of_day)
        if part is None:
            return (
                f"time_of_day must be one of: {', '.join(dates.TIMES_OF_DAY)}. Ask the caller if "
                "it isn't clear, then call again."
            )
        if part == "evening":
            return (
                f"There are no evening consultations. Say they start at {all_times()}, and ask "
                "which suits. Then call again."
            )
        part, index = ("" if part == "any" else part), None
    req["preferred_day"], req["time_of_day"], req["time_index"] = preferred, part, index
    return ""


def all_times() -> str:
    said = [say_time(i) for i in range(len(TIMES))]
    return ", ".join(said[:-1]) + " and " + said[-1]


def say_time(index: int) -> str:
    h, m = TIMES[index]
    suffix = "am" if h < 12 else "pm"
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''}{suffix}"


def say_day(conv, day: date) -> str:
    """'tomorrow, Thursday, October 15th'; 'today, ...' for today."""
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


def _slot(day: date, index: int) -> dict:
    return {"date": day.isoformat(), "index": index}


def free_slots(conv, req: dict, start: date, last: date) -> list[dict]:
    """The free times from `start` to `last`: with Cal.com attached, those it has free (it
    raises CalendarError when it can't say); otherwise the mock calendar's."""
    calendar = api_client.free_starts(conv, start, last, type_id(req))
    out = []
    day = start
    while day <= last:
        if day.weekday() in BUSINESS_DAYS:
            for i, (h, _m) in enumerate(TIMES):
                if req["time_of_day"] == "morning" and h >= 12:
                    continue
                if req["time_of_day"] == "afternoon" and h < 12:
                    continue
                if calendar is not None:
                    free = (day.isoformat(), start_of(i)) in calendar
                else:
                    free = not api_client.slot_taken(conv, day, i)
                if free:
                    out.append(_slot(day, i))
        day += timedelta(days=1)
    return out


def find_slot(conv, req: dict) -> tuple[dict | None, str]:
    """The soonest free time from the day asked for (or tomorrow), skipping any the caller
    turned down, at the time they named if one is free. Returns the slot and a note to say
    first when it isn't what they asked for."""
    today = dates.today(conv)
    earliest = today + timedelta(days=1)
    last = earliest + timedelta(days=DAYS_AHEAD)
    note = ""
    start = earliest
    if req["preferred_day"]:
        wanted = date.fromisoformat(req["preferred_day"])
        if wanted <= today:
            note = "Consultations can't be booked for today; the earliest are from tomorrow. "
        elif wanted > last:
            note = (
                f"We book up to three weeks ahead, until {say_day(conv, last)}; this is "
                "the latest we have. "
            )
            start = last - timedelta(days=6)
        elif wanted.weekday() not in BUSINESS_DAYS:
            note = "Consultations are on weekdays only. "
            start = wanted
        else:
            start = wanted
    skip = {(s["date"], s["index"]) for s in req["rejected"]}
    slots = [
        s
        for s in free_slots(conv, req, start, last)
        if (s["date"], s["index"]) not in skip
    ]
    if not slots:
        return None, ""
    if req["time_index"] is not None:
        at_time = [s for s in slots if s["index"] == req["time_index"]]
        same_day = [s for s in at_time if s["date"] == slots[0]["date"]]
        if same_day or (at_time and not req["preferred_day"]):
            return (same_day or at_time)[0], note
        if not note:
            note = (
                f"{say_time(req['time_index'])} isn't free then; this is the nearest. "
            )
        return slots[0], note
    if req["preferred_day"] and not note and slots[0]["date"] != req["preferred_day"]:
        tod = f" in the {req['time_of_day']}" if req["time_of_day"] else ""
        when = say_day(conv, date.fromisoformat(req["preferred_day"]))
        note = f"Nothing is free on {when}{tod}; this is the next. "
    return slots[0], note


# --- What's needed, the question and the state -----------------------------------------------


def contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


def missing(req: dict) -> str:
    """The next thing to ask, or "" when the question can be asked."""
    if not req["area"]:
        return "area"
    if not req["name"] and not req["phone"]:
        return "name and number"
    if not req["name"]:
        return "name"
    if not req["phone"]:
        return "number"
    if not req["format"]:
        return "format"
    if AREAS[req["area"]]["other_party"] and not req["other_party"]:
        return "other party"
    if req["email_needed"] and not req["email"]:
        return "email"
    if req["types"] and not req["type"]:
        return "consultation type"
    return ""


def formats_words(area: str) -> str:
    words = [FORMAT_WORDS[f] for f in AREAS[area]["formats"]]
    return (
        ", ".join(words[:-1]) + " or " + words[-1]
        if len(words) > 2
        else " or ".join(words)
    )


def question(conv, req: dict, with_number: bool = True, with_email: bool = True) -> str:
    """'Shall I book your immigration consultation for Monday, November 2nd at 9am by phone, on
    five one two, five five five, zero one four two', then with Cal.com ', with the
    confirmation to sam dot rivera at gmail dot com'."""
    when = say_slot(conv, req["chosen"])
    how = FORMAT_WORDS[req["format"]]
    if req["booked"]:
        q = f"Shall I move your consultation to {when} {how}"
    else:
        kind = f", as {say_type(req['type'])}," if req["type"] else ""
        q = f"Shall I book your {req['area']} consultation{kind} for {when} {how}"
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
        ("area", req["area"]),
        ("slot", say_slot(conv, req["chosen"]) if req["chosen"] else ""),
        ("format", req["format"]),
        ("number", contact(req)),
        ("name", req["name"]),
        ("other party", req["other_party"]),
        (
            "email",
            say_email(req["email"]) if req["email_needed"] and req["email"] else "",
        ),
        ("consultation type", say_type(req["type"]) if req["type"] else ""),
    ]


def _gap_line(conv, req: dict, gap: str) -> str:
    if gap == "area":
        return (
            "Ask in one short question what the consultation is about, then call "
            "update_consultation with it."
        )
    already = " If the caller already said it, call update_consultation with it now, without asking."
    if gap == "name and number":
        return (
            "Ask for their full name and the best number to reach them in one question, then "
            "call update_consultation with both." + already
        )
    if gap == "email":
        return (
            "Ask for their email address, for the booking confirmation, then call "
            "add_booking_details with it written as an address. If they have none or won't give "
            "one, pass 'none'. If they already said it, call add_booking_details with it now."
        )
    if gap == "consultation type":
        return (
            f"Ask which kind of consultation they'd like: {say_types(req['types'])}. Then call "
            "add_booking_details with consultation_type set to the one they choose."
        )
    if gap in ("name", "number"):
        what = "full name" if gap == "name" else "best number to reach them"
        return (
            f"Ask only for their {what}, then call update_consultation with it."
            + already
        )
    if gap == "format":
        return (
            f"Ask how they'd like to meet: {formats_words(req['area'])}. Then call "
            "update_consultation with it." + already
        )
    who = AREAS[req["area"]]["other_party"]
    return (
        f"The conflict check needs {who}'s full name. If the caller already named them, call "
        "update_consultation with that name now, without asking. Otherwise ask, with the reason "
        "in the same sentence and the caller's own word for them: 'For our conflict check, so we "
        f"never act for both sides, what is {who.replace('the ', 'your ', 1)}'s full name?' If "
        "they won't say, pass 'declined'."
    )


def state(conv, req: dict | None = None) -> str:
    req = req or request(conv)
    number = (
        "the number they're calling from"
        if req["phone_from_caller_id"]
        else contact(req)
    )
    area = req["area"] or "not known yet"
    lines = [
        f"Task: a consultation ({area}{', ' + req['matter'] if req['matter'] else ''})",
        "Time offered: "
        + (say_slot(conv, req["chosen"]) if req["chosen"] else "not yet"),
        "Name: " + (req["name"] or "not given"),
        "Number: " + (number or "not given"),
        "Meeting: " + (FORMAT_WORDS.get(req["format"], "") or "not given"),
    ]
    if req["email_needed"]:
        lines.append("Email: " + (say_email(req["email"]) or "not given"))
    if req["type"]:
        lines.append("Consultation type: " + say_type(req["type"]))
    if req["area"] in AREAS and AREAS[req["area"]]["other_party"]:
        lines.append("Conflict check name: " + (req["other_party"] or "not given"))
    if req["rejected"]:
        lines.append(
            "Turned down: " + ", ".join(say_slot(conv, x) for x in req["rejected"])
        )
    lines.append(
        "Booked: " + (say_slot(conv, req["booked"]) if req["booked"] else "no")
    )
    gap = missing(req)
    if req["booked"] and not req["chosen"]:
        nxt = "Booked. Ask if there's anything else."
    elif gap:
        nxt = _gap_line(conv, req, gap)
    else:
        nxt = (
            "Wait for the answer to the booking question. A yes or an acknowledgement ('okay', "
            "'sure') is a yes: call book_consultation with caller_confirmed='true'. A hedge or a "
            "question back: answer or wait, then call book_consultation with "
            "caller_confirmed='false' and ask the question it gives. "
            "A no: call find_consultation_slots with wants_different_time='true'."
        )
    return confirm.call_state(lines, nxt)


def fee_line(conv, req: dict) -> str:
    """The fee, said once, the first time a tool answers for this consultation."""
    if req["fee_said"] or not req["area"]:
        return ""
    req["fee_said"] = True
    fee = dates.attr(conv, "policy_consultation_fee")
    if fee:
        return f'Say the fee once, briefly: "A first consultation is {fee}."'
    return ""


def calendar_down(conv, req: dict):
    """Cal.com couldn't say which times are free: book nothing and put the caller through."""
    req["chosen"], req["calendar_down"] = None, True
    save(conv, req)
    from functions.handoff import cant_finish

    return cant_finish(
        conv, "API_ERROR", "I can't check the attorneys' calendar just now"
    )


def next_step(conv, req: dict, lead: str = "") -> str:
    """Save the request, then ask for what's missing, or offer the soonest free time as the
    booking question. When Cal.com can't be checked it returns the transfer (calendar_down)."""
    req["calendar_down"] = False
    req["email_needed"] = api_client.calendar_attached(conv)
    lead = " ".join(x for x in (lead, fee_line(conv, req)) if x)
    gap = missing(req)
    if not gap and req["email_needed"] and not req["type"] and not req["types"]:
        try:
            req["types"] = api_client.event_type_choices(conv)  # once per call
        except connectors_calendar.CalendarError:
            return calendar_down(conv, req)
        gap = missing(req)
    if gap:
        save(conv, req)
        lead = f"{lead} " if lead else ""
        return f"{lead}Saved. Still needed: {gap}. {_gap_line(conv, req, gap)}\n\n{state(conv, req)}"
    if not req["chosen"]:
        try:
            slot, note = find_slot(conv, req)
        except connectors_calendar.CalendarError:
            return calendar_down(conv, req)
        if not slot:
            save(conv, req)
            return (
                "There are no free consultation times that match in the next three weeks. Say "
                "so, and ask for another day or time of day, or offer to take a message "
                f"(start_message). Book nothing.\n\n{state(conv, req)}"
            )
        req["chosen"] = slot
        if note:
            lead = f'{lead} Say first: "{note.strip()}"'.strip()
    save(conv, req)
    changed, mode = confirm.readback_changes(conv, KEY, fields(conv, req))
    also = "; ".join(f"the {k}: {v}" for k, v in changed.items() if k == "other party")
    with_number = mode == "full" or "number" in changed
    with_email = mode == "full" or "email" in changed
    ask = confirm.ask_yes_no(
        question(conv, req, with_number, with_email),
        also if mode == "changes" else "",
        lead,
    )
    return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{state(conv, req)}"


def text_question(req: dict) -> str:
    """The text offer. In a family matter the offer is the safety question itself."""
    if req["area"] == "family":
        return "Is it safe to text you at this number?"
    return "Shall I text you a confirmation?"


def set_text_fields(conv, req: dict) -> None:
    """The state the confirmation text template reads (config/sms_templates.yaml)."""
    day = date.fromisoformat(req["booked"]["date"])
    conv.state.site_name = dates.attr(conv, "site_name")
    conv.state.consultation_sms_area = req["area"]
    conv.state.consultation_sms_when = (
        f"{day.strftime('%a %b')} {day.day} at {say_time(req['booked']['index'])}"
    )
    conv.state.consultation_sms_format = FORMAT_WORDS[req["format"]]
    conv.state.consultation_sms_ref = req["booked_ref"]
