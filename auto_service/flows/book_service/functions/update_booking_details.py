import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from flows.book_service.functions.find_service_time import (
    advance,
    booking_request,
    request_state,
    save,
)
from functions import idnv
from functions.handoff import transfer as handoff
from functions.start_tow_in import begin_tow_in

MAX_UNCLEAR = 3  # unusable phone numbers before the caller is put through


def _not_captured(conv, req: dict) -> str | dict:
    req["phone_unclear"] += 1
    save(conv, req)
    if req["phone_unclear"] >= MAX_UNCLEAR:
        return handoff(
            conv,
            "BOOKING_DETAILS_NOT_CAPTURED",
            "Sorry, I'm having trouble getting that down. Let me put you through to the service "
            "desk to finish the booking. One moment please.",
        )
    return (
        f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR}): ask for the "
        "full number, including the area code. Then call update_booking_details again "
        f"with whatever they say, even if it's the same as before.\n\n{request_state(conv)}"
    )


@func_description(
    "Save the booking details: the car, what's wrong with it, the caller's name, the best phone number and whether they want a loaner. Call it whenever the caller gives or corrects any of these. Once a time is offered and the details are known, it gives you the question to book it."
)
@func_parameter(
    "vehicle",
    "The car's year, make and model, e.g. '2019 Honda Civic'. Empty if not given.",
)
@func_parameter(
    "concern",
    "What's wrong with the car, briefly, in the caller's words. Empty if not given.",
)
@func_parameter(
    "full_name",
    "The caller's first and last name, e.g. 'Karen Whitley'. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The best contact number the caller gave, as digits, e.g. '3035550162'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "ride",
    "For a drop-off: 'loaner', or 'none' if they don't want one. Empty if not said.",
)
def update_booking_details(
    conv: Conversation,
    flow: Flow,
    vehicle: str,
    concern: str,
    full_name: str,
    phone_number: str,
    ride: str,
):
    if conv.state.do_not_drive_sign:
        return begin_tow_in(conv, conv.state.do_not_drive_sign, vehicle)
    if conv.state.booked_id:
        return "This service is already booked. For another one, call start_booking."
    req = booking_request(conv)
    car = shop.clean_text(vehicle)
    if car:
        req["vehicle"] = car
    text = shop.clean_text(concern)
    if text:
        req["concern"] = text
    name = shop.clean_name(full_name)
    if name:
        req["name"] = name
    wanted = shop.parse_ride(ride)
    if wanted is None:
        return shop.must_be("ride", shop.RIDES)
    if wanted:
        req["ride"] = wanted
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_source"] = digits, "given"
        else:
            return _not_captured(conv, req)
    save(conv, req)
    return advance(conv, req, [], search=False)
