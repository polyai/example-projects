from _gen import *  # <AUTO GENERATED>
from functions import orders


def track_entry(conv: Conversation, flow: Flow):
    """Entry gate: unverified callers go to verify_caller and come back here."""
    conv.state.task = "track"
    gate = orders.require(conv, "track_order")
    if gate:
        return gate

    conv.write_metric("ORDER_STATUS_FLOW_INITIATED", write_once=True)
    flow.goto_step("Track Order", "caller verified")
    orders_ = orders.caller_orders(conv)
    which = (
        f" If the caller has already said which order, pass its order_number. "
        f"{orders.order_number_rule(orders_)}"
        if len(orders_) > 1
        else ""
    )
    return (
        f"Call get_order_status now. Don't ask which order first.{which}\n\n"
        + orders.call_state(conv, ["Task: track an order"], "Call get_order_status.")
    )
