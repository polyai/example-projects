from _gen import *  # <AUTO GENERATED>
from flows.take_message.functions.take_message import TOPICS, message_state, new_message
from functions import connector_flows


@func_description(
    "Take a message for the store team: a special order or an item not in the stock system, a product question staff must answer, a message for staff, a complaint, a product that hurt someone, a caller who wants the manager or a person, or anything else."
)
@func_parameter(
    "topic",
    "One of: special_order, product_question, staff, complaint, injury, manager, other. 'injury' when a product hurt someone or a product is a safety risk.",
)
@func_parameter(
    "about",
    "What the message is about, in a few words, if the caller has said: for a special order, the item they want ('a 24-inch snow shovel'). Empty string otherwise.",
)
def start_message(conv: Conversation, topic: str, about: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE", write_once=True)
    # The gate transfers first when real-time config switches messages off.
    gate = connector_flows.gate(conv, "take_message")
    if gate:
        return gate
    wanted = str(topic or "").strip().lower()
    if wanted not in TOPICS:
        return f"topic must be one of: {', '.join(TOPICS)}. Call start_message again with one."
    msg = new_message(wanted)
    msg["text"] = " ".join(str(about or "").split())
    conv.state.message = msg
    conv.goto_flow("take_message")
    return (
        "Ask for their name and number, and what the message is if the state below doesn't have "
        "it, one at a time, skipping anything they've said. For a special order the item is the "
        "message. Then call take_message with what they give. Never promise a callback or a "
        f"reply time.\n\n{message_state(conv)}"
    )
