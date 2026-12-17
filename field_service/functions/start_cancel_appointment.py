from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "Enter cancellation on an actual request, never mere acknowledgement."
)
def start_cancel_appointment(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_APPOINTMENT")
    gate = connector_flows.gate(conv, "cancel_appointment")
    if gate:
        return gate
    conv.goto_flow("cancel_appointment")
