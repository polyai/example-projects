"""Messages for the office or the dispatch team: what a message needs, its question
and its state.

Shared by start_message and take_message. Truck status, billing, damage claims, impounds,
tows too long to quote by phone and callers who want a person all leave a message. Nobody is promised a
callback or a reply time: the template can't make one.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, idnv

TOPICS = ("job_status", "billing", "damage", "impound", "long_tow", "other")
BAD_TOPIC = f"topic must be one of: {', '.join(TOPICS)}. Pick the one that fits, then call again."
TOPIC_WORDS = {
    "job_status": "a message about your job",
    "billing": "a message about your bill",
    "damage": "a message about the damage",
    "impound": "a message about your impounded vehicle",
    "long_tow": "a message about a long tow",
    "other": "a message",
}
# Truck status and long tows go to the dispatch team; the rest to the office.
DISPATCH_TOPICS = ("job_status", "long_tow")
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = "On a yes or an 'okay', call take_message again with caller_confirmed='true'."


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def new_message(topic: str = "other") -> dict:
    return {
        "topic": topic if topic in TOPICS else "other",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "job_number": "",
        "text": "",
        "phone_unclear": 0,
        "saved": False,
    }


def message(conv) -> dict:
    msg = conv.state.office_message
    return {**new_message(), **msg} if isinstance(msg, dict) else new_message()


def save(conv, msg: dict) -> None:
    conv.state.office_message = msg


def team(msg: dict) -> str:
    return "our dispatch team" if msg["topic"] in DISPATCH_TOPICS else "the office"


def contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(msg["phone"])


def fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("topic", msg["topic"]),
        ("name", msg["name"]),
        ("contact", contact(msg)),
        ("text", msg["text"]),
        ("job", msg["job_number"]),
    ]


def question(msg: dict) -> str:
    """'Shall I pass a message about your bill to the office for Rachel Huang, on nine one
    six, five five five, zero one three one'."""
    q = f"Shall I pass {TOPIC_WORDS[msg['topic']]} to {team(msg)} for {msg['name']}"
    if msg["phone"] and not msg["phone_from_caller_id"]:
        q += f", on {idnv.spell_phone(msg['phone'])}"
    return q


def missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"]:
        return "what the message is"
    return ""


def message_state(conv) -> str:
    msg = message(conv)
    gap = missing(msg)
    nxt = (
        f"Ask for {gap}, then call take_message with it."
        if gap
        else "Wait for the answer to passing the message on. A yes or an 'okay' is a yes. A hedge "
        "or a question back: answer it, then call take_message with caller_confirmed='false' and "
        "ask the question it gives."
    )
    lines = [
        f"Task: a message for {team(msg)} ({msg['topic'].replace('_', ' ')})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Job number: " + (msg["job_number"] or "none given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
