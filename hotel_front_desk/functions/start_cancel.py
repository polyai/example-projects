from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description("The caller wants to cancel a reservation they already have.")
def start_cancel(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_RESERVATION")
    gate = connector_flows.gate(conv, "cancel_reservation")
    if gate:
        return gate
    conv.goto_flow("cancel_reservation")
    return "The caller is verified. Carry on with the reservation the next instruction names."
