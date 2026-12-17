from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "A guest staying with us now wants something brought to the room (towels, toiletries, pillows, blankets, an iron, a crib) or the room cleaned."
)
def start_housekeeping(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "HOUSEKEEPING")
    gate = connector_flows.gate(conv, "housekeeping")
    if gate:
        return gate
    conv.goto_flow("housekeeping")
    return "The caller is verified. Carry on with the next instruction."
