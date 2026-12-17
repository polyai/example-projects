from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the director: a child's absence, a question about a child already enrolled, billing, a caller who wants a person, or anything else the director must answer. Never for a pickup change or where a child is: that's flag_child_safety."
)
@func_parameter("topic", "One of: absence, enrolled_child, billing, person, other.")
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    wanted = str(topic or "").strip().lower()
    msg = messages.request(conv)
    if msg["ref"]:
        msg = messages.fresh(wanted)
    elif wanted in messages.TOPICS:
        msg["topic"] = wanted
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    return (
        "If the caller has already said their name, number or what the message is about, call "
        "take_message with it now. Otherwise ask for their name. Never promise a callback or a "
        f"reply time.\n\n{messages.state(conv)}"
    )
