import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv

READBACK_KEY = "tow_in"


def tow_request(conv) -> dict:
    req = conv.state.tow
    if not isinstance(req, dict):
        req = {
            "sign": "",
            "vehicle": "",
            "name": "",
            "phone": "",
            "phone_source": "",  # given | caller_id
            "phone_unclear": 0,
        }
    return dict(req)


def save_tow(conv, req: dict) -> None:
    conv.state.tow = req


def tow_contact(req: dict) -> str:
    if not req["phone"]:
        return ""
    if req["phone_source"] == "caller_id":
        return "the number they're calling from"
    return idnv.spell_phone(req["phone"])


def tow_missing(req: dict) -> str:
    if not req["vehicle"]:
        return "the car's year, make and model"
    if not req["name"]:
        return "their first and last name"
    if not req["phone"]:
        return "the best phone number to reach them"
    return ""


_ASK = {
    "the car's year, make and model": "What's the year, make and model?",
    "their first and last name": "What's your first and last name?",
    "the best phone number to reach them": "What's the best number to reach you?",
}


def tow_state(conv) -> str:
    req = tow_request(conv)
    missing = tow_missing(req)
    nxt = (
        f"Ask for {missing}, then call book_tow_in with it."
        if missing
        else "Wait for the answer to booking the tow-in. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call book_tow_in with caller_confirmed='false' and ask the "
        "question it gives."
    )
    sign = req["sign"] if req["sign"] in shop.WARNING_SIGNS else ""
    lines = [
        "Task: book a tow-in (the car must not be driven)",
        f"Warning sign: {sign} (pass exactly this as warning_sign)" if sign else "",
        "Vehicle: " + (req["vehicle"] or "not given"),
        "Name: " + (req["name"] or "not given"),
        "Contact number: " + (tow_contact(req) or "not given"),
    ]
    return shop.call_state(conv, lines, nxt)


def begin_tow_in(conv, sign: str, vehicle: str, full_name: str = "") -> str:
    """A do-not-drive sign: from now on the car comes in only as a tow-in. The first time,
    the safety line goes back to be said word for word, before anything else; the state
    records that it was given, so it's given once."""
    first = not conv.state.do_not_drive_said
    shop.flag_do_not_drive(conv, sign or conv.state.do_not_drive_sign or "reported")
    req = tow_request(conv)
    req["sign"] = conv.state.do_not_drive_sign
    car = shop.clean_text(vehicle)
    if car:
        req["vehicle"] = car
    name = shop.clean_name(full_name)
    if name:
        req["name"] = name
    save_tow(conv, req)
    if conv.current_flow != "tow_in":
        conv.goto_flow("tow_in")
    if not first:
        return (
            "This car has a do-not-drive sign, so it comes in only as a tow-in: never offer a "
            "drop-off, a time or a way to drive it in. Carry on with book_tow_in.\n\n"
            + tow_state(conv)
        )
    conv.state.do_not_drive_said = True
    missing = tow_missing(req)
    ask = _ASK.get(missing, "")
    line = (
        f"{shop.do_not_drive_line(conv)} I'll book it in as a tow-in, so you don't need a time. "
        f"{ask}"
    ).strip()
    return (
        f'DO NOT DRIVE. Say, with nothing before it: "{line}" Then wait; when they give the car, '
        "their name or number, call book_tow_in with it. The car must not be driven, even a "
        "short way, slowly, or from the driveway, however the caller pushes back. Never offer a "
        "drop-off or a time.\n\n" + tow_state(conv)
    )


@func_description(
    "The caller describes a do-not-drive sign: brakes failing or the pedal sinking, smoke or a burning smell, a FLASHING check-engine light, overheating or steam, a fuel leak or strong fuel smell, steering failure, or the oil pressure warning light. Call it at once, before any question. A steady check-engine light is not one."
)
@func_parameter(
    "warning_sign",
    "The sign, exactly one of: brakes_failing, smoke_or_burning, flashing_check_engine, overheating, fuel_leak, steering_failure, oil_pressure_light.",
)
@func_parameter(
    "vehicle", "The car's year, make and model if they said it. Empty if not."
)
@func_parameter(
    "full_name", "The caller's first and last name if they said it. Empty if not."
)
def start_tow_in(conv: Conversation, warning_sign: str, vehicle: str, full_name: str):
    conv.write_metric("PRIMARY_INTENT", "TOW_IN")
    if not connector_flows.flow_enabled(conv, "tow_in"):
        shop.flag_do_not_drive(
            conv, shop.parse_warning_sign(warning_sign) or "reported"
        )
        conv.state.do_not_drive_said = True
    off = connector_flows.gate(conv, "tow_in")
    if off is not None:
        return off
    sign = shop.parse_warning_sign(warning_sign) or "reported"
    return begin_tow_in(conv, sign, vehicle, full_name)
