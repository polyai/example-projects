from _gen import *  # <AUTO GENERATED>
from flows.take_message.functions.take_message import TOPICS, message_state
from functions import connector_flows


@func_description(
    "Take a message for the clinic team: test results, prescription refills, records, bills, a caller who wants someone when the front desk is closed, or an urgent note about an emergency."
)
@func_parameter(
    "topic",
    "One of: results, prescription, records, billing, urgent, other. 'urgent' only for the emergencies in your instructions.",
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    gate = connector_flows.gate(conv, "take_message", verify=False)
    if gate:
        return gate
    wanted = str(topic or "").strip().lower()
    if wanted not in TOPICS:
        return f"topic must be one of: {', '.join(TOPICS)}. Call start_message again with one."
    conv.state.message = {
        "topic": wanted,
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "text": "",
        "phone_unclear": 0,
        "saved": False,
    }
    conv.goto_flow("take_message")
    if wanted == "urgent":
        lead = 'Say only: "I can flag this as urgent for the clinic team. What\'s your name and number?"'
    else:
        lead = "Ask for their name, and what the message is, unless they've said."
    return (
        f"{lead} Then call take_message with what they give.\n\n{message_state(conv)}"
    )
