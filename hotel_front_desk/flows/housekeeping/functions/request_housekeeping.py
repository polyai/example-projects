from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv, in_house, stays
from functions.handoff import required_handoff as handoff

READBACK_KEY = "housekeeping"
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call request_housekeeping again with "
    "caller_confirmed='true'."
)

# TEMPLATE: what a housekeeping request can name (the model's item key -> what it is), as the
# PMS takes it. Whether the hotel has an item, and what it costs, come from the website.
ITEMS = {
    "towels": "towels",
    "toiletries": "toiletries",
    "pillows": "pillows",
    "blankets": "blankets",
    "iron": "an iron",
    "crib": "a crib",
    "room_cleaning": "room cleaning",
}
# A rollaway, sofa or extra bed, or an air mattress: not something this request can place.
EXTRA_BED = "extra_bed"
# Anything else housekeeping doesn't bring.
OTHER = "other"
MAX_ITEM_WORDS = 8  # longer requests are named by item in the question


def _keys(value) -> list[str] | None:
    """The item keys the model passed, comma-separated; None if any isn't a known key."""
    keys = [k.strip().lower() for k in str(value or "").split(",") if k.strip()]
    if any(k not in ITEMS and k not in (EXTRA_BED, OTHER) for k in keys):
        return None
    return list(dict.fromkeys(keys))


def _when(conv, timing: str) -> tuple[str, str]:
    """(for the question, for the done line). No arrival time is promised."""
    if not stays.blank(timing):
        said = " ".join(str(timing).split())
        return f"for {said}", f"for {said}"
    return "now", "as soon as they can"


def housekeeping_question(items: str, room: str, when: str) -> str:
    """'Shall I send two bath towels to room 318 now'."""
    if items == "room cleaning":
        return f"Shall I have housekeeping clean room {room} {when}"
    return f"Shall I send {items} to room {room} {when}"


@func_description(
    "Place a housekeeping request for the guest staying now. Call it whenever the caller gives or corrects their room number, what they want, or when; it checks what housekeeping brings, gives you the question, and places the request after a yes."
)
@func_parameter(
    "room_number", "The room number the caller said, e.g. '318'. Empty if not said."
)
@func_parameter(
    "items",
    "What they want, as item keys separated by commas, each exactly one of: towels, toiletries (shampoo, soap, toothbrush), pillows, blankets, iron, crib (or a cot), room_cleaning, extra_bed (a rollaway, sofa bed, extra bed or air mattress), other (anything else). E.g. 'towels, crib'. Empty if not said.",
)
@func_parameter(
    "request",
    "What they asked for in their words, with any quantities, e.g. 'two bath towels and a crib'. Empty if not said.",
)
@func_parameter(
    "timing", "When they want it, if they said, e.g. 'at 3pm'. Empty for now."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def request_housekeeping(
    conv: Conversation,
    flow: Flow,
    room_number: str,
    items: str,
    request: str,
    timing: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "housekeeping")
    stay = stays.stay_in_house(conv)
    if not stay:
        return in_house.no_stay(conv, "housekeeping")
    if not stays.blank(room_number) or not conv.state.room_checked:
        problem = in_house.check_room(conv, room_number, "request_housekeeping")
        if problem:
            return problem
        conv.state.room_checked = True

    if not stays.blank(items):
        keys = _keys(items)
        if keys is None:
            return (
                "items must be keys from: "
                + ", ".join([*ITEMS, EXTRA_BED, OTHER])
                + ", separated "
                "by commas. Call again with them."
            )
        conv.state.housekeeping_items = keys
        conv.state.housekeeping_request = " ".join(str(request or "").split())
    keys = (
        conv.state.housekeeping_items
        if isinstance(conv.state.housekeeping_items, list)
        else []
    )
    said = conv.state.housekeeping_request or ""
    if not keys:
        return "Ask what they'd like brought to the room, then call request_housekeeping with it."
    if EXTRA_BED in keys:
        return (
            "An extra bed isn't something you can request on this call. Say so, answer anything "
            "else about it only from what you know about the hotel, and offer to take a message "
            "for the front desk (call start_message if they want one)."
        )
    if OTHER in keys:
        return (
            "That isn't something housekeeping brings by phone. Say so, and offer to take a "
            "message for the front desk (call start_message if they want one)."
        )
    wanted = [ITEMS[k] for k in keys]
    if not said or len(said.split()) > MAX_ITEM_WORDS:
        said = " and ".join(wanted)
    named = said
    if "room cleaning" in wanted and len(wanted) == 1:
        named = "room cleaning"
    when_q, when_done = _when(conv, timing)
    question = housekeeping_question(
        named, stay["room_number"] or conv.state.guest_room, when_q
    )
    fields = [("items", named), ("when", when_q)]
    if not stays.readback_is_current(conv, READBACK_KEY, fields):
        stays.readback_changes(conv, READBACK_KEY, fields)
        return (
            f"NOT REQUESTED YET. {stays.ask_yes_no(question)} {ON_YES}\n\n"
            + stays.call_state(
                conv,
                ["Task: housekeeping request", f"Request: {named}, {when_q}"],
                "Wait for the answer. A yes or an acknowledgement ('okay', 'sure') is a yes: "
                "call request_housekeeping with caller_confirmed='true'. A hedge or a question back: answer "
                "or wait, then call request_housekeeping with caller_confirmed='false' and ask the question "
                "it gives.",
            )
        )
    if not stays.is_true(caller_confirmed):
        return stays.ask_again(question, ON_YES, "request_housekeeping")

    try:
        api_client.request_housekeeping(conv, stay["id"], wanted, when_q)
    except Exception:
        conv.log.error("request_housekeeping failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't place that just now. Let me put you through to the front "
            "desk. One moment please.",
        )
    stays.forget_readback(conv, READBACK_KEY)
    conv.state.housekeeping_items = []
    conv.state.housekeeping_request = ""
    conv.write_metric("HOUSEKEEPING_REQUESTED", ", ".join(wanted))
    if named == "room cleaning":
        done = f"Done. Housekeeping will clean your room {when_done}."
    else:
        done = f"Done. Housekeeping will bring {named} to your room {when_done}."
    conv.exit_flow()
    return f'REQUESTED: housekeeping has it. Say: "{done}" Then ask if there\'s anything else.'
