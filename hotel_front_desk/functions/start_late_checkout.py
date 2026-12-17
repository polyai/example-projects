from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description("A guest staying with us now wants a late checkout.")
def start_late_checkout(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "LATE_CHECKOUT")
    gate = connector_flows.gate(conv, "late_checkout")
    if gate:
        return gate
    conv.goto_flow("late_checkout")
    return "The caller is verified. Carry on with the next instruction."
