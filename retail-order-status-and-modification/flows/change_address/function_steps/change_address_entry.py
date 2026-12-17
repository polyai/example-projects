from _gen import *  # <AUTO GENERATED>
from flows.change_address.functions.save_new_address import TOOL, WHICH, address_reply
from functions import orders


def change_address_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the order to re-address (none, one or several)."""
    conv.state.task = "change_address"
    gate = orders.require(conv, "change_address")
    if gate:
        return gate

    conv.write_metric("MODIFY_ORDER_FLOW_INITIATED", write_once=True)
    flow.goto_step("Change Address", "caller verified")
    pick = orders.pick_order(conv, "")
    orders_ = pick.orders
    if pick.order:
        reply = address_reply(conv, pick.order)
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
        "If the caller has already said which order, call save_new_address with its order_number "
        "(and the new address if they gave it). Otherwise: "
        + orders.which_order_instruction(orders_, conv, TOOL, WHICH)
    )
