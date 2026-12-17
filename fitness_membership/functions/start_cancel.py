from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description("The caller wants to cancel their membership.")
def start_cancel(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_MEMBERSHIP")
    conv.state.cancel = None
    gate = connector_flows.gate(conv, "cancel_membership")
    if gate:
        return gate
    conv.goto_flow("cancel_membership")
    return "The caller is verified. Carry on with the cancellation the next instruction gives."
