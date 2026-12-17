from _gen import *  # <AUTO GENERATED>
from flows.take_message.functions.take_message import (
    REASONS,
    emergency_number,
    message_state,
)
from functions import connector_flows


@func_description(
    "Take a message for the manager: a complaint about a visit, a fee the caller wants reviewed, anything else, or a caller who wants someone while the salon is closed. Also flags a reaction after a visit as urgent for the salon team."
)
@func_parameter(
    "reason",
    "One of: reaction, complaint, fee_review, other. 'reaction' only for the reaction cases in your instructions.",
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
    if wanted == "reaction":
        number = emergency_number(conv)
        lead = (
            "If the caller mentioned swelling or any trouble breathing or swallowing and you "
            f'haven\'t yet said "Please call {number} now." on this call, your reply this turn is '
            f'only "Please call {number} now.", even if they said they will call {number}; ask for '
            'their name and number only in your next reply. Otherwise say only: "I can flag this '
            "as urgent for the salon team. What's your name and number?\""
        )
    else:
        lead = "Ask for their name, and what the message is, unless they've said."
    return (
        f"{lead} Then call take_message with what they give.\n\n{message_state(conv)}"
    )
