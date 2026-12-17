from _gen import *  # <AUTO GENERATED>
from functions import orders


@func_description("The caller wants to cancel an order.")
def start_cancel_order(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_ORDER", write_once=True)
    # The gate transfers first when real-time config switches cancellations off.
    gate = orders.require(conv, "cancel_order")
    if gate:
        return gate
    conv.goto_flow("cancel_order")
