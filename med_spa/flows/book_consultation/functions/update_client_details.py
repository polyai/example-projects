from _gen import *  # <AUTO GENERATED>
from functions import consultations, dates, idnv
from functions.booking import (
    booking_request,
    next_step,
    offer_or_question,
    request_state,
    save,
)
from functions.handoff import handoff

MAX_UNCLEAR = 3  # unusable mobile numbers before the caller is put through


def _clean_name(value) -> str:
    name = " ".join(str(value or "").split())
    if name.lower() in ("", "na", "none", "unknown"):
        return ""
    return " ".join(w.capitalize() if w.islower() else w for w in name.split())


@func_description(
    "Save who the consultation is for: the client's name, the mobile for the deposit link, and whether they're 18 or older. Call it whenever the caller gives or corrects any of these. Once a time is offered and the details are known, it gives you the question to book it."
)
@func_parameter(
    "full_name",
    "The client's first and last name, e.g. 'Jasmine Ortega'. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The mobile number the caller gave for the deposit link, as digits, e.g. '7205550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "over_18",
    "'true' if the caller confirmed they're 18 or older, 'false' if they said they're under 18. Empty if not asked or not answered.",
)
def update_client_details(
    conv: Conversation, flow: Flow, full_name: str, phone_number: str, over_18: str
):
    if conv.state.booked_id:
        return (
            "This consultation is already booked. For another one, call start_booking; to move "
            "it, call start_reschedule."
        )
    req = booking_request(conv)
    name = _clean_name(full_name)
    if name:
        req["name"] = name
    age = str(over_18 or "").strip().lower()
    if age == "false":
        req["adult"] = "no"
        save(conv, req)
        conv.write_metric("UNDER_18_NOT_BOOKED")
        conv.exit_flow()
        return (
            f"Not booked. Tell the caller, kindly, that we see clients {consultations.MIN_AGE} "
            "and older, so you can't book this consultation. Then ask if there's anything else."
        )
    if age == "true":
        req["adult"] = "yes"
    if not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if idnv.is_valid_phone(digits):
            req["phone"], req["phone_from_caller_id"] = digits, False
        else:
            req["phone_unclear"] += 1
            save(conv, req)
            if req["phone_unclear"] >= MAX_UNCLEAR:
                return handoff(
                    conv,
                    "BOOKING_DETAILS_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting that down. Let me put you through to the "
                    "front desk to finish the booking. One moment please.",
                )
            return (
                f"NOT CLEAR (attempt {req['phone_unclear']} of {MAX_UNCLEAR}): ask for the "
                "full mobile number, including the area code. Then call "
                "update_client_details again with whatever they say, even if it's the same as "
                f"before.\n\n{request_state(conv)}"
            )
    save(conv, req)
    if not req.get("offer"):
        return f"Saved. {next_step(conv, req)}\n\n{request_state(conv)}"
    return offer_or_question(conv, req)
