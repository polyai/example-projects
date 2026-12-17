"""The take-a-message task, shared by start_message and take_message."""

from _gen import *  # <AUTO GENERATED>
from functions import gym, idnv

TOPICS = ("billing", "complaint", "injury", "join", "person", "other")
TOPIC_WORDS = {
    "billing": "a billing message",
    "complaint": "your complaint",
    "injury": "an urgent note about your injury",
    "join": "your details about joining",
    "person": "a message",
    "other": "a message",
}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call take_message again with "
    "caller_confirmed='true'."
)


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def message_request(conv) -> dict:
    msg = conv.state.message
    if not isinstance(msg, dict):
        msg = {
            "topic": "other",
            "name": "",
            "phone": "",
            "phone_from_caller_id": False,
            "text": "",
            "phone_unclear": 0,
            "saved": False,
        }
    return dict(msg)


def contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(msg["phone"])


def message_fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("topic", msg["topic"]),
        ("name", msg["name"]),
        ("contact", contact(msg)),
        ("text", msg["text"]),
    ]


def message_question(msg: dict) -> str:
    """'Shall I pass a billing message to the club team for Olivia Grant, on three zero three,
    five five five, zero one three five'."""
    question = (
        f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the club team for {msg['name']}"
    )
    if msg["phone"] and not msg["phone_from_caller_id"]:
        question += f", on {idnv.spell_phone(msg['phone'])}"
    return question


def missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"]:
        return "what happened" if msg["topic"] == "injury" else "what the message is"
    return ""


def message_state(conv) -> str:
    msg = message_request(conv)
    gap = missing(msg)
    nxt = (
        f"Ask for {gap}, then call take_message with it."
        if gap
        else "Wait for the answer to passing the message on. A yes or an acknowledgement ('okay', 'sure') is a yes: "
        "call take_message with caller_confirmed='true'. A hedge or a question back: answer "
        "or wait, then call take_message with caller_confirmed='false' and ask the question "
        "it gives."
    )
    lines = [
        f"Task: take a message ({msg['topic']}{', urgent' if msg['topic'] == 'injury' else ''})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return gym.call_state(conv, lines, nxt)
