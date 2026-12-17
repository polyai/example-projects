from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "The caller wants to move an appointment they already have for their pet to another day or time."
)
def start_reschedule(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "RESCHEDULE_APPOINTMENT")
    conv.state.reschedule = None
    gate = connector_flows.gate(conv, "reschedule_appointment")
    if gate:
        return gate
    conv.goto_flow("reschedule_appointment")
    return "The caller is verified. Carry on with the appointment the next instruction names."
