from _gen import *  # <AUTO GENERATED>
from flows.take_message.functions.take_message import TOPICS, message_state, new_message
from functions import connector_flows
from functions.config_utils import get_emergency_number


@func_description(
    "Take a message for the manager: catering, a complaint, a lost item, a caller who wants the manager, or anything else. Also flags an allergic reaction as urgent."
)
@func_parameter(
    "topic",
    "One of: reaction, catering, complaint, lost_item, manager, other. 'reaction' only for the allergic reaction case in your instructions.",
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE", write_once=True)
    wanted = str(topic or "").strip().lower()
    off = connector_flows.switched_off(conv, "take_message")
    if off:
        return off
    conv.state.takeout_message = new_message(wanted if wanted in TOPICS else "other")
    conv.goto_flow("take_message")
    if wanted == "reaction":
        call = f"Please call {get_emergency_number(conv)} now."
        lead = (
            f'If you haven\'t yet said "{call}" on this call, your reply this turn is only '
            f'"{call}"; ask for their name and number only in your next reply. Otherwise say '
            'only: "I can flag this as urgent for the team. What\'s your name and number?"'
        )
    else:
        lead = "Ask for their name, and what the message is, unless they've said."
    return (
        f"{lead} Then call take_message with what they give.\n\n{message_state(conv)}"
    )
