from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, dates, messages


@func_description(
    "Take a message for the office: moving or cancelling an existing clean, billing, feedback, work we don't do, a caller who wants to leave a message for a person, or anything else the tools can't do."
)
@func_parameter(
    "topic", "One of: reschedule, cancel, billing, feedback, person, other."
)
def start_message(conv: Conversation, topic: str):
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    wanted = str(topic or "").strip().lower()
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    msg = messages.new_message(wanted)
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    first = ""
    policy = dates.attr(conv, "policy_cancellation")
    if msg["topic"] in ("reschedule", "cancel") and policy:
        first = f'First tell them our policy, in these words: "{policy}" Then take the message. '
    return (
        f"{first}Take a message for the office. If they've already given their name, number or "
        "the message, call take_message with it now; otherwise ask for their name. Never promise "
        f"a callback.\n\n{messages.message_state(conv)}"
    )
