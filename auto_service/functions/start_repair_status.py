from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv
from functions.repair_orders import order_digits


@func_description(
    "The caller wants to know about a car that's already with us: whether it's ready, its status, the total or the estimate. Call it as soon as that's clear. A caller who wants to leave a message (approving an estimate, a question for the advisor) goes to start_message."
)
@func_parameter(
    "order_number",
    "The repair order number if they said it, digits only. Empty if not given.",
)
def start_repair_status(conv: Conversation, order_number: str):
    conv.write_metric("PRIMARY_INTENT", "REPAIR_STATUS")
    off = connector_flows.gate(conv, "repair_status")
    if off is not None:
        return off
    wanted = order_digits(order_number)
    if wanted:
        conv.state.status_order = wanted
    gate = idnv.require(conv, "repair_status")
    if gate:
        return gate
    conv.goto_flow("repair_status")
    return "The caller is verified. Carry on with the order the next instruction names."
