from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "The caller wants to move a booking they already have to another day or time. Call it as soon as that's clear: it finds the booking, so never ask for its date or time first."
)
def start_move(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "MOVE_BOOKING")
    conv.state.move = None
    gate = connector_flows.gate(conv, "move_booking")
    if gate:
        return gate
    conv.goto_flow("move_booking")
    return (
        "The caller is verified. Carry on with the booking the next instruction names."
    )
