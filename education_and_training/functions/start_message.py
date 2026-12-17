from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the office team: a question about a current student, fees, a message for a teacher, a complaint, a caller who wants a person while the office is closed, or anything else the team must answer. Never for a safeguarding worry: that's flag_safeguarding."
)
@func_parameter(
    "topic", "One of: student, absence, billing, teacher, complaint, person, other."
)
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
