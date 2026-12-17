from _gen import *  # <AUTO GENERATED>
from functions import address, api_client, idnv, orders, sms, sms_capability
from functions.handoff import required_handoff as handoff

READBACK_KEY = "address"
MAX_UNCLEAR = 3  # answers that can't be made out as an address; the last one transfers
TOOL = "save_new_address"
WHICH = "Which one is it about?"
NOT_SAVED_LINE = (
    "I'm sorry, I'm not able to take that address down. I'll put you through to the team, who "
    "can change it for you. One moment, please."
)
FAILED_LINE = (
    "I'm sorry, I couldn't change that just now. I'll put you through to the team, who can do "
    "it for you. One moment, please."
)
ASK_ADDRESS = "What's the new address, with the ZIP code?"
ASK_PART = {
    "zip": ("And what's the ZIP code?", "zip_code"),
    "number": ("And what's the house or building number?", "house_number"),
}


def _pending(conv, order: dict) -> dict | None:
    change = conv.state.address_change
    if isinstance(change, dict) and change.get("order_number") == order["order_number"]:
        return change.get("address")
    return None


def _state(conv, next_line: str) -> str:
    return orders.call_state(conv, ["Task: change the delivery address"], next_line)


def _items(order: dict) -> str:
    return orders.short_items(order)


def address_reply(conv, order: dict) -> str:
    """What to say once the order is known: why it can't change, or ask for the address."""
    blocked = orders.address_block(order, conv)
    if blocked:
        conv.write_metric("MODIFY_ORDER_NOT_ALLOWED")
        offer, follow = "", ""
        if (
            sms_capability.ready(conv, "store_link")
            and orders.in_transit(order)
            and orders.tracking_url(order)
        ):
            offer = " " + sms.offer(conv, "tracking_link", order["order_number"])
            follow = (
                f" {orders.ON_YES} to the text offer: start_send_sms with sms_id='tracking_link', "
                "caller_agreed='true'."
            )
        if orders.cutoff_passed(order, conv):
            follow += " If they want the team: hand the call off."
        return (
            f'Say: "{blocked}{offer}" Don\'t offer a transfer unless they ask.{follow}\n\n'
            + _state(conv, "Help with whatever they want next.")
        )
    w = orders._Words(order["items"])
    lead = f"Your {_items(order)} {w.hasnt} shipped yet, so I can change where {w.its_short} going."
    return (
        f'Say: "{lead} {ASK_ADDRESS}" (just "What\'s the new address?" if that would repeat what '
        f"they've said), or if they've already given it, call {TOOL} with it now. Asked whether it "
        f"changes when it arrives: \"It shouldn't, as it hasn't shipped yet.\" Where it's going "
        f"now, only if they ask that: {order['shipping_address']}. {orders.call_again(TOOL)}\n\n"
        + _state(conv, "Get the new delivery address.")
    )


def confirm_question(order: dict, addr: dict, only: list[str] | None = None) -> str:
    """The readback and the question, built in code: 'So that's four five Elm Street, New
    York, New York, one zero zero zero two. Shall I send your backpack there instead?'.
    After a correction, only what changed."""
    if only is not None:
        changed = address.spoken(addr, only)
        return f"{changed[0].upper()}{changed[1:]}. Shall I send it there instead?"
    return f"So that's {address.spoken(addr)}. Shall I send your {_items(order)} there instead?"


def _readback(conv, order: dict, addr: dict) -> str:
    """The readback and its question, built in code and returned as data to say word for
    word: the model dropped the repeated "New York, New York" and the street type when it
    built the readback itself."""
    fields = address.readback_fields(addr)
    changed, mode = orders.readback_text(
        conv, READBACK_KEY, [("order", order["order_number"])] + fields
    )
    only = (
        None
        if mode == "full" or "order" in changed
        else [c for c in changed if c != "order"]
    )
    question = confirm_question(order, addr, only)
    orders.asked(conv, READBACK_KEY, question)
    lead = "Sorry about that. " if only else ""
    city, _, state = address.spoken_parts(addr)["place"].partition(", ")
    twin = (
        f' The city and the state are both "{city}": say both.'
        if city and city == state and (only is None or "place" in only)
        else ""
    )
    return (
        f'NOT SAVED YET. Say this word for word, every word kept: "{lead}{question}"{twin} Then '
        f"wait for their answer. {orders.ON_YES}, call {TOOL} with caller_confirmed='true'; a "
        "correction goes in new_address (only the parts that changed) with "
        "caller_confirmed='false'.\n\n"
        + _state(conv, "Wait for the caller's answer to the readback.")
    )


@func_description(
    "Pick the order, take the new delivery address, read it back and save it once the caller has agreed to the readback question this tool gave you. Call it whenever the caller says which order, gives or corrects the address, or answers the question, even if it's the same as before."
)
@func_parameter(
    "order_number",
    "The order number of the order to re-address, from the list this tool or the step gave you; never read it aloud. 'none' if what the caller describes isn't on the list. Empty string if it's the order already being discussed.",
)
@func_parameter(
    "new_address",
    'The parts of the address the caller gave this time, as a JSON object with any of these keys: {"house_number": "45", "street": "Elm Street", "unit": "apartment 3B", "city": "New York", "state": "NY", "zip_code": "10002"}. house_number and zip_code as digits, street with its type in full (\'Elm Street\', not \'Elm St\'), state as its two-letter code. Leave out parts they didn\'t give. Empty string if they gave none.',
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure', 'sounds good' or 'go on' in answer to that question is agreement; a correction, an answer to something else, or real hesitation is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, one moment.", 3), ("Just a moment.", 3)],
)
def save_new_address(
    conv: Conversation,
    flow: Flow,
    order_number: str,
    new_address: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return orders.require(conv, "change_address")

    pick = orders.pick_order(conv, order_number)
    order, orders_ = pick.order, pick.orders
    if not order:
        if not orders_:
            return "Say: \"I can't see any recent orders on your account.\" Then ask if there's anything else."
        if pick.problem == orders.INVALID:
            return orders.invalid_order(orders_, order_number, TOOL)
        if pick.problem == orders.NOT_LISTED:
            return orders.no_matching_order(orders_, conv, TOOL)
        return orders.which_order_instruction(orders_, conv, TOOL, WHICH)
    if orders.address_block(order, conv):
        return address_reply(conv, order)

    addr = _pending(conv, order)
    if str(new_address or "").strip():
        given, problems = address.check(new_address)
        if problems:
            misses = int(conv.state.address_misses or 0) + 1
            conv.state.address_misses = misses
            if misses >= MAX_UNCLEAR:
                conv.state.address_misses = 0
                return handoff(
                    conv,
                    "MODIFY_ORDER_ADDRESS_NOT_CAPTURED",
                    NOT_SAVED_LINE,
                    "CUSTOMER_SERVICE",
                )
            return (
                f"NOT A VALID ADDRESS (attempt {misses} of {MAX_UNCLEAR}): {'; '.join(problems)}. "
                "Nothing was taken from this call. If you can fix it from what the caller said, "
                f"call {TOOL} again with it fixed; otherwise ask them for that part again. "
                f"{orders.call_again(TOOL)}"
            )
        if given:
            conv.state.address_misses = 0
            addr = address.merge(addr, given)
            conv.state.address_change = {
                "order_number": order["order_number"],
                "address": addr,
            }
    if not addr:
        return f'Ask: "{ASK_ADDRESS}" {orders.call_again(TOOL)}'
    gap = address.missing(addr)
    if gap:
        if gap == "street":
            return f'Ask: "{ASK_ADDRESS}" {orders.call_again(TOOL)}'
        question, key = ASK_PART[gap]
        return (
            f'Ask only for the missing part: "{question}" Pass just that as {key} in '
            f"new_address. {orders.call_again(TOOL)}"
        )

    fields = [("order", order["order_number"])] + address.readback_fields(addr)
    if not orders.readback_is_current(conv, READBACK_KEY, fields):
        return _readback(conv, order, addr)
    if str(caller_confirmed).strip().lower() != "true":
        question = orders.last_question(conv, READBACK_KEY)
        orders.asked(conv, READBACK_KEY, question)
        return (
            f'NOT SAVED YET. Answer anything they asked, then ask again: "{question}" '
            f"{orders.ON_YES}, call {TOOL} with caller_confirmed='true'.\n\n"
            + _state(conv, "Wait for the caller's answer to the readback.")
        )

    try:
        api_client.update_delivery_address(
            conv, order["order_number"], address.formatted(addr)
        )
    except Exception:
        conv.log.error("update_delivery_address failed", exc_info=True)
        return handoff(conv, "MODIFY_ORDER_FAIL", FAILED_LINE, "CUSTOMER_SERVICE")

    conv.write_metric("ORDER_ADDRESS_MODIFIED")
    conv.state.task = ""
    conv.state.address_change = None
    orders.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    return (
        f"SAVED. Say: \"I've changed the delivery address for your {_items(order)}, and you'll "
        f'get an email confirming it. {orders.ANYTHING_ELSE}"'
    )
