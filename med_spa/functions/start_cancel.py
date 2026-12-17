from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description("The caller wants to cancel a consultation they already have.")
def start_cancel(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_CONSULTATION")
    gate = connector_flows.gate(conv, "cancel_consultation")
    if gate:
        return gate
    conv.goto_flow("cancel_consultation")
    return "The caller is verified. Carry on with the consultation the next instruction names."
