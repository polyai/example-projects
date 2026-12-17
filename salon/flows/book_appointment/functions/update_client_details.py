from _gen import *  # <AUTO GENERATED>
from flows.book_appointment.functions.find_appointment_time import (
    booking_request,
    next_step,
    offer_or_question,
    request_state,
    save,
)
from functions import bookings, idnv
from functions.handoff import handoff

MAX_UNCLEAR_PHONE = 3  # unusable phone numbers before the caller is put through


def _clean_name(value) -> str:
    name = " ".join(str(value or "").split())
    if name.lower() in ("", "na", "none", "unknown"):
        return ""
    return " ".join(w.capitalize() if w.islower() else w for w in name.split())


@func_description(
    "Save who the booking is for: the caller's name and the best phone number. Call it whenever the caller gives or corrects either one. Once a time is offered and both are known, it gives you the question to book it."
)
@func_parameter(
    "full_name",
    "The caller's first and last name, e.g. 'Maria Lopez'. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The best contact number the caller gave, as digits, e.g. '5035550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
def update_client_details(
    conv: Conversation, flow: Flow, full_name: str, phone_number: str
):
    if conv.state.booked_booking_id:
        return (
            "This booking is already made. For another service, call start_booking; to move it, "
            "call start_move."
        )
    req = booking_request(conv)
    name = _clean_name(full_name)
    if name:
        req["name"] = name
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_from_caller_id"] = digits, False
        elif not bookings.blank(phone_number):
            req["phone_unclear"] += 1
            save(conv, req)
            if req["phone_unclear"] >= MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "BOOKING_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the salon team to finish the booking. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask "
                "for the full number, starting with the area code. Then call "
                "update_client_details again with whatever they say, even if it's the same as "
                f"before.\n\n{request_state(conv)}"
            )
    save(conv, req)
    if not req.get("offer"):
        return f"Saved. {next_step(conv, req)}\n\n{request_state(conv)}"
    return offer_or_question(conv, req)
