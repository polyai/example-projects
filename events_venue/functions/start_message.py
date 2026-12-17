from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the events team: a booked event (changes, guest counts, menus), catering, vendors, a date less than two weeks away, a caller who wants a person, or anything else the events team must answer."
)
@func_parameter(
    "topic", "One of: new_event, existing_event, catering, vendor, person, other."
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    gate = connector_flows.gate(conv, "take_message")
    if gate:
        return gate
    wanted = str(topic or "").strip().lower()
    msg = messages.request(conv)
    if msg["ref"]:
        msg = messages.fresh(wanted)
    elif wanted in messages.TOPICS:
        msg["topic"] = wanted
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    return (
        "If the caller has already said their name, number or what the message is about, call "
        "take_message with it now. Otherwise ask for their name. Never promise a callback or a "
        f"reply time.\n\n{messages.state(conv)}"
    )
