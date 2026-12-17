from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "The caller wants to move a consultation they already have to another day or time."
)
def start_reschedule(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "RESCHEDULE_CONSULTATION")
    conv.state.reschedule = None
    gate = connector_flows.gate(conv, "reschedule_consultation")
    if gate:
        return gate
    conv.goto_flow("reschedule_consultation")
    return "The caller is verified. Carry on with the consultation the next instruction names."
