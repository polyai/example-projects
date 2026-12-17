from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "The caller wants to check or ask about a reservation they already have (dates, room, price, cancellation deadline)."
)
def start_check_reservation(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CHECK_RESERVATION")
    gate = connector_flows.gate(conv, "check_reservation")
    if gate:
        return gate
    conv.goto_flow("check_reservation")
    return "The caller is verified. Carry on with the reservation the next instruction names."
