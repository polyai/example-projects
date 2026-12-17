from _gen import *  # <AUTO GENERATED>
from functions import connector_flows

ASK = "Of course. What would you like me to pass on?"


@func_description(
    "Immediately take a message or callback request for the team, retaining details."
)
def start_take_message(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    conv.state.entry_said = True  # the flow's entry step says nothing more
    conv.goto_flow("take_message")
    return (
        "If they've already said the message, call take_message with it now, before you reply. "
        f'Otherwise say: "{ASK}"'
    )
