from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the office: billing, a past visit, a complaint, work we don't do, a caller who wants to leave a message for a person, or anything else the tools can't do."
)
@func_parameter("topic", "One of: billing, past_visit, complaint, person, other.")
def start_message(conv: Conversation, topic: str):
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    wanted = str(topic or "").strip().lower()
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    messages.save(conv, messages.new_message(wanted))
    conv.goto_flow("take_message")
    return (
        "Take a message for the office. If they've already given their name, number or the "
        "message, call take_message with it now; otherwise ask for their name. Never promise a "
        f"callback.\n\n{messages.message_state(conv)}"
    )
