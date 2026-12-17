from _gen import *  # <AUTO GENERATED>
from flows.take_message.functions.take_message import TOPICS, message_state
from functions import connector_flows


@func_description(
    "Take a message for the service team: an estimate, a bill, a complaint, work we can't book, or a caller who wants someone when the service desk is closed."
)
@func_parameter("topic", "One of: estimate, billing, complaint, other.")
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message")
    if off is not None:
        return off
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
    return (
        "Ask for their name, and what the message is, unless they've said. Then call "
        f"take_message with what they give.\n\n{message_state(conv)}"
    )
