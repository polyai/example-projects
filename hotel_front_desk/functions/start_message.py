from _gen import *  # <AUTO GENERATED>
from flows.take_message.functions.take_message import REASONS, message_state
from functions import connector_flows

PRIVACY_LINE = (
    "For our guests' privacy I can't confirm who is staying with us, but I can take a message, "
    "and if that person is a guest, the front desk will pass it on."
)


@func_description(
    "Take a message for the front desk: a message for a guest, a late cancellation for the manager to review, billing, lost property, a change to a reservation, a caller who wants a person while the front desk is closed, or anything else. Not for emergencies: use flag_urgent."
)
@func_parameter(
    "reason",
    "One of: guest_message (a message for someone who may be staying), late_cancel_review, other.",
)
def start_message(conv: Conversation, reason: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    gate = connector_flows.gate(conv, "take_message", verify=False)
    if gate:
        return gate
    wanted = str(reason or "").strip().lower()
    conv.state.message = {
        "reason": wanted if wanted in REASONS else "other",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "text": "",
        "phone_unclear": 0,
        "saved": False,
    }
    conv.goto_flow("take_message")
    if wanted == "guest_message":
        lead = (
            f'Unless you\'ve already said it on this call, say: "{PRIVACY_LINE}" Then ask for '
            "their name and the message, unless they've said them."
        )
    else:
        lead = "Ask for their name, and what the message is, unless they've said."
    return (
        f"{lead} Then call take_message with what they give.\n\n{message_state(conv)}"
    )
