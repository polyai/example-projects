from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages, policy


@func_description(
    "Take a message for the office: a change to a move already booked, a damage claim, a bill, a caller who wants a person when they can't be put through, or anything else the tools can't do."
)
@func_parameter(
    "topic", "One of: existing_move, damage_claim, billing, wants_person, other."
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message")
    if off is not None:
        return off
    wanted = str(topic or "").strip().lower()
    if wanted not in messages.TOPICS:
        return (
            f"topic must be one of: {', '.join(messages.TOPICS)}. Call start_message again "
            "with one."
        )
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    msg = messages.new_message(wanted)
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    first = ""
    claims = policy.damage_claims(conv)
    if msg["topic"] == "damage_claim":
        first = (
            f'First say you\'re sorry, and tell them how claims work, in these words: "{claims}" '
            if claims
            else "First say you're sorry. "
        ) + "Never promise that anything is covered or will be paid for. "
    elif msg["topic"] == "wants_person":
        first = "Say you can take a message for the office. "
    return (
        f"{first}Take a message for the office. If they've already given their name, number or "
        "the message, call take_message with it now; otherwise ask for their name. Never promise "
        f"a callback.\n\n{messages.message_state(conv)}"
    )
