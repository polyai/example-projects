from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "The caller wants to cancel an appointment they already have for their pet."
)
def start_cancel(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_APPOINTMENT")
    gate = connector_flows.gate(conv, "cancel_appointment")
    if gate:
        return gate
    conv.goto_flow("cancel_appointment")
    return "The caller is verified. Carry on with the appointment the next instruction names."
