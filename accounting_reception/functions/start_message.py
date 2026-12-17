from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for someone at the firm: a question about a return, documents, an invoice, the portal, anything only a preparer can answer, or a caller who wants a person when no one can take the call. Call it as soon as they want to leave a message or you offer one and they accept."
)
@func_parameter(
    "recipient",
    "The first name of who it's for, in lower case, if the caller named them or it's clear from the team line ('sam'). Empty if not clear yet.",
)
@func_parameter(
    "reason", "What it's about, briefly, in the caller's words. Empty if not said."
)
def start_message(conv: Conversation, recipient: str, reason: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    msg = messages.new_message()
    who, known = messages.recipient(conv, recipient)
    if who and known:
        msg["recipient"] = who
    elif not messages.team(conv):
        msg["recipient"] = messages.DEFAULT_RECIPIENT
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    team = messages.team(conv)
    team_line = (
        f'Who handles what: "{team}" The message goes to the one person there who handles that '
        "kind of work, or the person the caller names; someone who says they're a client of one "
        "person goes to that person. "
        if team
        else "It goes to the team (no team line is set up). "
    )
    return (
        f"Take a message. {team_line}If they've already said who it's for, their name, number "
        "or the message, call take_message with it now; otherwise ask for what's missing, one "
        "thing at a time. You can't see client files: never say whether a return is filed or a "
        f"refund is coming.\n\n{messages.message_state(conv)}"
    )
