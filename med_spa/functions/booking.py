"""The new-booking request: what the caller has said so far, the offer, the question.

Shared by start_booking and the Book Consultation tools (find_consultation_time,
update_client_details, book_consultation), so every tool says the same next step.
"""

from _gen import *  # <AUTO GENERATED>
from functions import consultations, idnv

READBACK_KEY = "new_booking"
# The details the booking question names. A number the caller gave is in it (their only
# chance to catch a misheard digit); the calling number isn't read out.
QUESTION_FIELDS = ("type", "when", "name", "contact")


@func_description("[UTIL] New-booking helpers, not callable directly")
def booking(conv: Conversation):
    return "New-booking helpers module."


def booking_request(conv) -> dict:
    req = conv.state.booking
    if not isinstance(req, dict):
        req = {
            "type": "",
            "concern": "",
            "date_from": "",
            "date_to": "",
            "part": "",
            "time": "",
            "time_asked": False,
            "offer": None,
            "offer_said": None,
            "declined": [],
            "name": "",
            "phone": "",
            "phone_from_caller_id": False,
            "phone_unclear": 0,
            "adult": "",
        }
    return dict(req)


def save(conv, req: dict) -> None:
    conv.state.booking = req


def contact_text(req: dict) -> str:
    if not req["phone"]:
        return ""
    if req["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(req["phone"])


def offer_text(conv, req: dict) -> str:
    offer = req["offer"]
    k = req["type"]
    when = consultations.say_when(conv, offer["date"], offer["time"])
    return f"{consultations.article(k)} {consultations.label(k)} {consultations.on_when(when)}"


def booking_fields(conv, req: dict) -> list[tuple[str, str]]:
    offer = req.get("offer") or {}
    return [
        ("type", consultations.label(req["type"]) if req["type"] else ""),
        (
            "when",
            consultations.say_when(conv, offer["date"], offer["time"]) if offer else "",
        ),
        ("name", req["name"]),
        ("contact", contact_text(req)),
        ("adult", req["adult"]),
    ]


def book_question(conv, req: dict) -> str:
    """'Shall I book an injectables consultation for Jasmine Ortega tomorrow at 2pm, on
    seven two zero, five five five, zero one four two'."""
    offer = req["offer"]
    k = req["type"]
    when = consultations.on_when(
        consultations.short_when(conv, offer["date"], offer["time"])
    )
    question = f"Shall I book {consultations.article(k)} {consultations.label(k)} for {req['name']} {when}"
    if req["phone"] and not req["phone_from_caller_id"]:
        question += f", on {idnv.spell_phone(req['phone'])}"
    return question


def confirm_booking(conv, req: dict) -> str:
    """Record what the caller is about to hear and return the question."""
    consultations.readback_changes(conv, READBACK_KEY, booking_fields(conv, req))
    return consultations.ask_yes_no(book_question(conv, req))


def missing_detail(req: dict) -> str:
    if not req["name"]:
        return "the client's first and last name"
    if not req["phone"]:
        return "the best mobile number for the deposit link"
    if req["adult"] != "yes":
        return "whether they're 18 or older (\"Can I confirm you're 18 or older?\")"
    return ""


def next_step(conv, req: dict) -> str:
    if not req["type"]:
        return (
            "Ask what they'd like to address, then call find_consultation_time with it."
        )
    if not (req["date_from"] or req["part"] or req["time"] or req["time_asked"]):
        return (
            "Ask what day and time of day suit them, then call find_consultation_time."
        )
    if not req.get("offer"):
        return "Call find_consultation_time to find a time to offer."
    missing = missing_detail(req)
    if missing:
        return f"Ask for {missing}, then call update_client_details with it."
    return (
        "Wait for the answer to booking it, or a change. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call book_consultation with caller_confirmed='false' and "
        "ask the question it gives."
    )


def request_state(conv) -> str:
    req = booking_request(conv)
    offer = req.get("offer")
    lines = [
        "Task: book a consultation",
        "Consultation: "
        + (consultations.label(req["type"]) if req["type"] else "not given"),
        "Concern: " + (req["concern"] or "not given"),
        "Asked for: " + consultations.say_asked(conv, req),
        "Offered: "
        + (
            consultations.say_when(conv, offer["date"], offer["time"])
            if offer
            else "nothing yet"
        ),
        "Client: " + (req["name"] or "name not given"),
        "Mobile: " + (contact_text(req) or "not given"),
        "18 or older: " + (req["adult"] or "not confirmed"),
    ]
    return consultations.call_state(conv, lines, next_step(conv, req))


def offer_or_question(conv, req: dict, note: str = "") -> str:
    """Once a time is offered: ask for the detail still missing, or give the question to book it. Shared by find_consultation_time and update_client_details."""
    calling = conv.state.caller_phone or ""  # the caller ID, read by idnv.read_phone
    if req["name"] and not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_from_caller_id"] = calling, True
        save(conv, req)
    missing = missing_detail(req)
    if missing:
        ask = f"ask for {missing}, and call update_client_details with it."
        if req.get("offer_said") == req["offer"] and not note:
            return f"Now {ask}\n\n{request_state(conv)}"
        req["offer_said"] = req["offer"]
        save(conv, req)
        return (
            f"Tell the caller {offer_text(conv, req)} is available, in one short sentence. {note} "
            f"Then {ask}\n\n{request_state(conv)}"
        ).replace("  ", " ")
    confirm = confirm_booking(conv, req)
    on_yes = (
        "On a yes or an 'okay', call book_consultation with caller_confirmed='true'."
    )
    return f"{note} {confirm} {on_yes}".strip() + f"\n\n{request_state(conv)}"
