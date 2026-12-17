from _gen import *  # <AUTO GENERATED>
from functions import billing, connector_flows

ASK = "Of course. What would you like me to pass on?"


def message_entry(conv: Conversation, flow: Flow):
    """Entry: the flow's switch, then the Take Message step. No ID&V."""
    off = connector_flows.switched_off(conv, "take_message")
    if off:
        return off
    flow.goto_step("Take Message", "message started")
    if billing.take_entry_said(conv):
        return "Follow the previous tool response."
    return (
        "If they've already said the message, call take_message with it now, before you reply. "
        f'Otherwise say: "{ASK}"'
    )
