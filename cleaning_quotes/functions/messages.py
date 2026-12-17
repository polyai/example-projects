"""Messages for the office: what a message needs, its yes-or-no question and its state.

Shared by start_message and take_message. The office reads messages in office hours; nobody
is promised a callback.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, idnv

TOPICS = ("reschedule", "cancel", "billing", "feedback", "person", "other")
TOPIC_WORDS = {
    "reschedule": "your request to move your clean",
    "cancel": "your cancellation request",
    "billing": "a message about your bill",
    "feedback": "your feedback",
    "person": "a message",
    "other": "a message",
}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = "When the caller agrees (a yes or an 'okay'), call take_message again with caller_confirmed='true'."


@func_description("[UTIL] Office message helpers, not callable directly")
def messages(conv: Conversation):
    return "Office message helpers module."


def new_message(topic: str = "other") -> dict:
    return {
        "topic": topic if topic in TOPICS else "other",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "text": "",
        "phone_unclear": 0,
        "saved": False,
    }


def message(conv) -> dict:
    msg = conv.state.office_message
    return dict(msg) if isinstance(msg, dict) else new_message()


def save(conv, msg: dict) -> None:
    conv.state.office_message = msg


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
    ]


def question(msg: dict) -> str:
    """'Shall I pass your cancellation request to the office for Grace Tan, on five zero
    three, five five five, zero one three three'."""
    q = f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the office for {msg['name']}"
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
        else "Wait for the answer to passing the message on. A yes or an 'okay' is agreement. "
        "'Hmm' or a question back: call take_message with caller_confirmed='false' and ask the question it gives."
    )
    lines = [
        f"Task: a message for the office ({msg['topic'].replace('_', ' ')})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
