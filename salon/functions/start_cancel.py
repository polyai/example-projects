from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "The caller wants to cancel a booking they already have. Call it as soon as that's clear: it finds the booking, so never ask for its date or time first."
)
def start_cancel(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_BOOKING")
    gate = connector_flows.gate(conv, "cancel_booking")
    if gate:
        return gate
    conv.goto_flow("cancel_booking")
    return (
        "The caller is verified. Carry on with the booking the next instruction names."
    )
