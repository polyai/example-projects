from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, messages


@func_description(
    "Take a message for someone at the firm: an existing client with a question about their case or bill, a caller who wants to cancel or move a consultation booked earlier, or anyone who wants a person. Never for danger, a protective order, an ICE detention or a hearing within 48 hours: use start_urgent."
)
@func_parameter(
    "recipient",
    "Who it's for: 'immigration_attorney', 'family_attorney', 'employment_attorney', 'paralegal' (billing, invoices, documents, intake) or 'office' (the front desk, anyone at the firm); or a person's name as the caller said it. Empty if not said.",
)
@func_parameter(
    "reason", "What it's about, briefly, in the caller's words. Empty if not said."
)
@func_parameter(
    "is_urgent",
    "'true' if it's about danger, threats or violence, a protective order, an ICE detention or a hearing within 48 hours. Otherwise 'false'.",
)
def start_message(conv: Conversation, recipient: str, reason: str, is_urgent: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    if confirm.is_true(is_urgent):
        return f"NOT A MESSAGE: this is urgent. {messages.URGENT_LINE} Never take it as a message."
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    msg = messages.new_message()
    msg["recipient"] = messages.recipient(recipient)
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    return (
        "Take a message. If they've already said who it's for, their name, number or the "
        "message, call take_message with it now; otherwise ask for what's missing, one thing at a "
        "time. No case details on this line. Never confirm or deny that anyone is a client, and "
        f"never promise a callback.\n\n{messages.message_state(conv)}"
    )
