from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.messages import TOPICS, fresh, message_state


@func_description(
    "Take a message for the team: a treatment booking for an existing client, an aftercare question, a bill, a caller who wants someone when the front desk is closed, or an urgent note after a danger sign."
)
@func_parameter(
    "topic",
    "One of: treatment_booking, aftercare, billing, urgent, other. 'urgent' only for the danger cases in your instructions.",
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    gate = connector_flows.gate(conv, "take_message", verify=False)
    if gate:
        return gate
    wanted = str(topic or "").strip().lower()
    conv.state.message = fresh(wanted if wanted in TOPICS else "other")
    conv.goto_flow("take_message")
    if wanted == "urgent":
        lead = 'Say only: "I can flag this as urgent for the team. What\'s your name and number?"'
    else:
        lead = "Ask for their name, and what the message is, unless they've said."
    return (
        f"{lead} Then call take_message with what they give.\n\n{message_state(conv)}"
    )
