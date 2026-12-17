from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the office: an existing client or a deal already under way, a caller who wants a person, or anything else the tools can't do."
)
@func_parameter("topic", "One of: existing_client, wants_person, other.")
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    gate = connector_flows.gate(conv, "take_message")
    if gate:
        return gate
    wanted = str(topic or "").strip().lower() or "other"
    if wanted not in messages.TOPICS:
        return (
            "topic must be one of: existing_client, wants_person, other. Pick the one that fits, "
            "then call again."
        )
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    msg = messages.new_message(wanted)
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    return (
        "Take a message for the office. If they've already given their name, number or "
        "the message, call take_message with it now; otherwise ask for their name. Never confirm "
        "or deny that anyone is a client, and never promise a callback.\n\n"
        f"{messages.message_state(conv)}"
    )
