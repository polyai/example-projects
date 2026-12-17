from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the sales team: financing questions for the finance manager, an offer on a car, a caller who wants a person, or anything else the sales team must answer."
)
@func_parameter(
    "topic",
    "One of: financing (loans, credit, payments), offer (a price offer or discount on a car), deposit (holding a car), person (they want to speak to someone), other.",
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    gate = connector_flows.gate(conv, "take_message")
    if gate:
        return gate
    wanted = messages.topic_key(topic) or (
        "other" if not str(topic or "").strip() else ""
    )
    if not wanted:
        return messages.BAD_TOPIC
    msg = messages.request(conv)
    if msg["ref"] or msg["topic"] != wanted:
        keep = {k: msg[k] for k in ("name", "phone", "phone_from_caller_id")}
        msg = {**messages.fresh(wanted), **keep}
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    return (
        "If the caller has already said their name, number or what the message is about, call "
        "take_message with it now. Otherwise ask for their name. Never promise a callback or a "
        f"reply time.\n\n{messages.state(conv)}"
    )
