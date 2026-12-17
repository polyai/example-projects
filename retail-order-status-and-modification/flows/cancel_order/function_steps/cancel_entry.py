from _gen import *  # <AUTO GENERATED>
from flows.cancel_order.functions.process_cancel_order import TOOL, WHICH, cancel_reply
from functions import orders


def cancel_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the order to cancel (none, one or several)."""
    conv.state.task = "cancel"
    gate = orders.require(conv, "cancel_order")
    if gate:
        return gate

    conv.write_metric("CANCEL_ORDER_FLOW_INITIATED", write_once=True)
    flow.goto_step("Cancel Order", "caller verified")
    pick = orders.pick_order(conv, "")
    orders_ = pick.orders
    if pick.order:
        reply = cancel_reply(conv, pick.order)
        if len(orders_) > 1:
            # The order already being discussed: the caller may have named another one since.
            reply = (
                f"If the caller has named a different order, don't say this: call {TOOL} with "
                f"its order_number instead. {orders.order_number_rule(orders_)}\n\n"
                + reply
            )
        return reply
    if not orders_:
        return (
            "Say: \"I can't see any recent orders on your account. Is it possible you ordered with "
            'a different phone number, or as a guest?"'
        )
    return (
        "If the caller has already said which order, call process_cancel_order with its order_number "
        "and caller_confirmed='false'. Otherwise: "
        + orders.which_order_instruction(orders_, conv, TOOL, WHICH)
    )
