from _gen import *  # <AUTO GENERATED>
from functions import orders


@func_description("The caller wants to change the delivery address on an order.")
def start_change_address(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CHANGE_ADDRESS", write_once=True)
    gate = orders.require(conv, "change_address")
    if gate:
        return gate
    conv.goto_flow("change_address")
