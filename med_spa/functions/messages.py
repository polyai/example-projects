"""A message for the team: what the caller has said so far, the question, the call state.

Shared by start_message and the take_message tool.
"""

from _gen import *  # <AUTO GENERATED>
from functions import consultations, idnv

TOPICS = ("treatment_booking", "aftercare", "billing", "urgent", "other")
TOPIC_WORDS = {
    "treatment_booking": "a treatment booking request",
    "aftercare": "an aftercare question",
    "billing": "a billing message",
    "other": "a message",
}
READBACK_KEY = "message"
# TEMPLATE: set True once urgent notes page the provider on call. Until then the agent
# says only that the note is flagged, never that anyone was told.
CONNECTED = False


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def fresh(topic: str) -> dict:
    return {
        "topic": topic if topic in TOPICS else "other",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "text": "",
        "phone_unclear": 0,
        "saved": False,
    }


def message_request(conv) -> dict:
    msg = conv.state.message
    if not isinstance(msg, dict):
        msg = fresh("other")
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
    """'Shall I pass an aftercare question to the team for Jasmine Ortega, on seven two
    zero, five five five, zero one four two'."""
    question = f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the team for {msg['name']}"
    if msg["phone"] and not msg["phone_from_caller_id"]:
        question += f", on {idnv.spell_phone(msg['phone'])}"
    return question


def missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"] and msg["topic"] != "urgent":
        return "what the message is"
    return ""


def message_state(conv) -> str:
    msg = message_request(conv)
    gap = missing(msg)
    nxt = (
        f"Ask for {gap}, then call take_message with it."
        if gap
        else "Wait for the answer to saving the message. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call take_message with caller_confirmed='false' and ask "
        "the question it gives."
    )
    lines = [
        f"Task: take a message ({msg['topic']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return consultations.call_state(conv, lines, nxt)
