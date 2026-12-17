from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    connector_flows,
    idnv,
    orders,
    policy,
    sms,
    sms_capability,
    store_info,
)
from functions.handoff import required_handoff as handoff

READBACK_KEY = "cancel"
TOOL = "process_cancel_order"
WHICH = "Which one is it about?"
AGAIN = "Shall I go ahead and cancel it?"
FAILED_LINE = (
    "I'm sorry, I couldn't cancel that just now. I'll put you through to the team, who can do "
    "it for you. One moment, please."
)


def _fields(order: dict) -> list[tuple[str, str]]:
    return [("order", order["order_number"])]


def _state(conv, next_line: str) -> str:
    return orders.call_state(conv, ["Task: cancel an order"], next_line)


def confirm_question(order: dict, orders_: list[dict] | None = None) -> str:
    """The readback and the question: the items, and the last four digits only when the
    items alone don't pick out the order."""
    name = f"your order with the {orders.items_phrase(order['items'])}"
    if orders_ and any(
        o["order_number"] != order["order_number"] and orders.same_items(o, order)
        for o in orders_
    ):
        name += f", ending {orders.say_digits(orders.last_four(order))}"
    return f"That's {name}. Shall I cancel it for you?"


def charge_line(conv) -> str:
    """When a pending charge drops off, from policy_pending_charge_release_days; no timeframe
    when it's blank."""
    days = policy.charge_release(conv)
    return "any pending charge will drop off your card" + (
        f" within {days}" if days else ""
    )


def single_item_line(conv) -> str:
    """The answer to cancelling one item, from policy_partial_cancellation. This tool cancels
    whole orders only; where the store allows single items, the team does it."""
    if policy.partial_cancellation(conv):
        return (
            "I can only cancel the whole order from here, but the team can cancel single items. "
            "Shall I put you through to them?"
        )
    return (
        "I can only cancel the whole order, I'm afraid. Would you like me to cancel all of it, "
        "or shall I put you through to the team?"
    )


def _readback(conv, order: dict, again: bool) -> str:
    question = confirm_question(order, orders.caller_orders(conv))
    orders.readback_text(conv, READBACK_KEY, _fields(order))
    orders.asked(conv, READBACK_KEY, question)
    charge = charge_line(conv)
    if again:
        ask = f'Answer anything they asked first (the charge: "{charge}"), then ask: "{AGAIN}"'
    else:
        ask = (
            f'Ask: "{question}" Asked about the charge: "No, {charge}." Then: "{AGAIN}"'
        )
    single = (
        f' If they want to cancel one item, not the whole order: "{single_item_line(conv)}" '
        "On a yes to the team: hand the call off."
    )
    return (
        f"NOT CANCELLED YET. {ask} {orders.ON_YES}, call {TOOL} with caller_confirmed='true'."
        f"{single}\n\n"
        + _state(conv, "Wait for the caller's answer to the cancel question.")
    )


def cancel_reply(conv, order: dict) -> str:
    """What to say once the order is known: why it can't be cancelled, or the readback."""
    blocked = orders.cancel_block(
        order, bool(store_info.attr(conv, "returns_url")), conv
    )
    if blocked:
        conv.write_metric("CANCEL_ORDER_NOT_ALLOWED")
        offer = ""
        if (
            sms_capability.ready(conv, "store_link")
            and orders.items_with(order, (orders.api.SHIPPED, orders.api.DELIVERED))
            and store_info.attr(conv, "returns_url")
        ):
            offer = " " + sms.offer(conv, "returns_portal")
        follow = (
            f" {orders.ON_YES} to the text offer: start_send_sms with sms_id='returns_portal', "
            "caller_agreed='true'. A no to it: \"No problem at all. Is there anything else I can "
            'help with?"'
            if offer
            else ""
        )
        if orders.cutoff_passed(order, conv):
            follow += " If they want the team: hand the call off."
        return (
            f'Say: "{blocked}{offer}" Don\'t offer a transfer unless the line above does or they '
            f"ask.{follow}\n\n" + _state(conv, "Help with whatever they want next.")
        )
    return _readback(conv, order, again=False)


@func_description(
    "Pick the order to cancel, read it back, and cancel it once the caller has agreed to the readback question this tool gave you. Call it whenever the caller says which order or answers the question, even if it's the same as before."
)
@func_parameter(
    "order_number",
    "The order number of the order to cancel, from the list this tool or the step gave you; never read it aloud. 'none' if what the caller describes isn't on the list. Empty string if it's the order you already read back.",
)
@func_parameter(
    "reason", "Why they're cancelling, if they said. Empty string otherwise."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure', 'sounds good' or 'go on' in answer to that question is agreement; an answer to something else, a question back, or real hesitation is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, one moment.", 3), ("Just a moment.", 3)],
)
def process_cancel_order(
    conv: Conversation,
    flow: Flow,
    order_number: str,
    reason: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return orders.require(conv, "cancel_order")

    before = conv.state.selected_order_number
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
    if order["order_number"] != before:
        orders.forget_readback(conv, READBACK_KEY)

    if orders.cancel_block(order, conv=conv):
        return cancel_reply(conv, order)
    if not orders.readback_is_current(conv, READBACK_KEY, _fields(order)):
        return _readback(conv, order, again=False)
    if str(caller_confirmed).strip().lower() != "true":
        return _readback(conv, order, again=True)
    off = connector_flows.switched_off(conv, "cancel_order")
    if off:
        return off

    try:
        api_client.cancel_order(conv, order["order_number"], (reason or "").strip())
    except Exception:
        conv.log.error("cancel_order failed", exc_info=True)
        return handoff(conv, "CANCEL_ORDER_FAIL", FAILED_LINE, "CUSTOMER_SERVICE")

    if reason and reason.strip():
        conv.write_metric("CANCEL_REASON", reason.strip()[:100])
    conv.write_metric("CANCEL_ORDER_FLOW_SUCCESSFUL")
    conv.state.task = ""
    orders.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    name = orders.short_items(order)
    done = (
        f"I've cancelled your {name} order. You'll get a confirmation email shortly, and "
        f"{charge_line(conv)}. {orders.ANYTHING_ELSE}"
    )
    short = (
        f"I've cancelled your {name} order, and you'll get a confirmation email shortly. "
        f"{orders.ANYTHING_ELSE}"
    )
    return (
        f'CANCELLED. Say: "{done}" If you\'ve already told the caller about the charge on this '
        f'call, say this instead: "{short}"'
    )
