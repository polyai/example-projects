from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message: a current client asking about their project's schedule, crew, changes or billing, work we don't do, a caller who wants to leave a message for a person, or anything else the tools can't do."
)
@func_parameter(
    "for_whom",
    "'project_manager' for a question about a project we're working on now; 'office' for anything else.",
)
def start_message(conv: Conversation, for_whom: str):
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    bad = messages.bad_recipient(for_whom)
    if bad:
        return bad
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    messages.save(
        conv, messages.new_message(messages.recipient_of(for_whom) or "office")
    )
    conv.goto_flow("take_message")
    return (
        "Take a message. If they've already given their name, number or the message, call "
        "take_message with it now; otherwise ask for their name. Never promise a callback.\n\n"
        f"{messages.message_state(conv)}"
    )
