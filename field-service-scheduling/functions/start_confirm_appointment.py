from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description("Enter existing-visit confirmation: when/whether someone is coming.")
def start_confirm_appointment(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CONFIRM_APPOINTMENT")
    gate = connector_flows.gate(conv, "confirm_appointment")
    if gate:
        return gate
    conv.goto_flow("confirm_appointment")
