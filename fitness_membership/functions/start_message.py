from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the club team: a billing question, a complaint, an injury that happened at the club earlier, a caller who wants a person, or anything the topics can't answer."
)
@func_parameter(
    "topic",
    "One of: billing, complaint, injury, join, person, other. 'injury' for an injury that already happened; an emergency happening now is a call to the emergency number, not a message.",
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message", verify=False)
    if off:
        return off
    wanted = str(topic or "").strip().lower()
    conv.state.message = {
        **messages.message_request(conv),
        "topic": wanted if wanted in messages.TOPICS else "other",
        "saved": False,
    }
    conv.state.readbacks = {
        k: v
        for k, v in (conv.state.readbacks or {}).items()
        if k != messages.READBACK_KEY
    }
    conv.goto_flow("take_message")
    lead = (
        "Say you're sorry to hear that, and that you'll pass it to the club team as urgent. Give "
        "no medical advice."
        if wanted == "injury"
        else "Say you'll pass a message to the club team."
    )
    return (
        f"{lead} Ask for their name, and what the message is, unless they've said. Then call "
        f"take_message with what they give.\n\n{messages.message_state(conv)}"
    )
