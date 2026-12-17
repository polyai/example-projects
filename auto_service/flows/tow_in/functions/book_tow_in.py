import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv
from functions.handoff import transfer as handoff
from functions.start_tow_in import (
    READBACK_KEY,
    save_tow,
    tow_contact,
    tow_missing,
    tow_request,
    tow_state,
)

MAX_UNCLEAR = 3  # unusable phone numbers before the caller is put through
ON_YES = "On a yes or an 'okay', call book_tow_in again with caller_confirmed='true'."


def tow_fields(req: dict) -> list[tuple[str, str]]:
    return [
        ("vehicle", req["vehicle"]),
        ("name", req["name"]),
        ("contact", tow_contact(req)),
    ]


def tow_question(req: dict) -> str:
    """'Shall I book a tow-in for your 2015 Toyota Sienna, under Sandra Kim, on three zero
    three, five five five, zero one nine three'."""
    question = f"Shall I book a tow-in for your {req['vehicle']}, under {req['name']}"
    if req["phone"] and req["phone_source"] == "given":
        question += f", on {idnv.spell_phone(req['phone'])}"
    return question


@func_description(
    "Book the car in as a tow-in (no time needed). Call it whenever the caller gives or corrects the car, their name or their number; it gives you the question, and books the tow-in when called again after a yes."
)
@func_parameter(
    "vehicle",
    "The car's year, make and model, e.g. '2015 Toyota Sienna'. Empty if not given.",
)
@func_parameter("full_name", "The caller's first and last name. Empty if not given.")
@func_parameter(
    "phone_number",
    "The best contact number the caller gave, as digits, e.g. '3035550193'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "warning_sign",
    "The do-not-drive sign: brakes_failing, smoke_or_burning, flashing_check_engine, overheating, fuel_leak, steering_failure or oil_pressure_light.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, booking the tow-in now.", 3), ("Just a moment.", 3)],
)
def book_tow_in(
    conv: Conversation,
    flow: Flow,
    vehicle: str,
    full_name: str,
    phone_number: str,
    warning_sign: str,
    caller_confirmed: str,
):
    if conv.state.tow_booked_text:
        return (
            f'Already booked; don\'t book it again. Say: "{conv.state.tow_booked_text}" Then ask '
            "if there's anything else."
        )
    req = tow_request(conv)
    sign = shop.parse_warning_sign(warning_sign)
    if sign is None:
        return shop.must_be("warning_sign", shop.WARNING_SIGNS)
    if sign:
        req["sign"] = sign
        shop.flag_do_not_drive(conv, sign)
    car = shop.clean_text(vehicle)
    if car:
        req["vehicle"] = car
    name = shop.clean_name(full_name)
    if name:
        req["name"] = name
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_source"] = digits, "given"
        else:
            req["phone_unclear"] += 1
            save_tow(conv, req)
            if req["phone_unclear"] >= MAX_UNCLEAR:
                return handoff(
                    conv,
                    "EMERGENCY",
                    "Sorry, I'm having trouble getting your number. Please don't drive the car. "
                    "Let me put you through to the service desk. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR}): ask for "
                "the full number, including the area code. Then call book_tow_in again "
                f"with whatever they say, even if it's the same.\n\n{tow_state(conv)}"
            )
    calling = conv.state.caller_phone or ""
    if req["name"] and not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_source"] = calling, "caller_id"
    save_tow(conv, req)

    missing = tow_missing(req)
    if missing:
        return (
            f"NOT BOOKED YET. Never suggest driving the car. Ask for {missing}, then call "
            f"book_tow_in with it.\n\n{tow_state(conv)}"
        )

    question = tow_question(req)
    fields = tow_fields(req)
    if not shop.readback_is_current(conv, READBACK_KEY, fields):
        shop.readback_changes(conv, READBACK_KEY, fields)
        ask = shop.ask_yes_no(question)
        return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{tow_state(conv)}"
    if not shop.is_true(caller_confirmed):
        return shop.ask_again(question, ON_YES)

    try:
        booked = api_client.create_booking(
            conv,
            {
                "kind": "tow_in",
                "name": req["name"],
                "phone": req["phone"],
                "vehicle": req["vehicle"],
                "warning_sign": req["sign"],
            },
        )
    except Exception:
        conv.log.error("create_booking (tow-in) failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't book the tow-in just now. Please don't drive the car. Let me "
            "put you through to the service desk. One moment please.",
        )
    conv.state.tow_booked_id = booked["id"]
    conv.write_metric("TOW_IN_BOOKED", req["sign"])
    shop.forget_readback(conv, READBACK_KEY)
    towing = shop.attr(conv, "towing_info")
    done = (
        f"Your tow-in is booked, code {shop.say_code(booked['code'])}. {towing}".strip()
    )
    conv.state.tow_booked_text = done
    return (
        f'BOOKED as a tow-in. Say: "{done} Please don\'t drive it in the meantime." Then ask if '
        "there's anything else. Never suggest driving the car, even a short way or slowly. If "
        "they want to arrange their own tow, that's fine; the booking stands."
    )
