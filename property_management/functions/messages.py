"""Messages for the office: what a message needs, its yes-or-no question and its state.

Shared by start_message and take_message. Residents (rent, leases, parking, noise) and
prospects (the interest list, an application, an accommodation or assistance-animal request)
leave a message, as does anything else. Nobody is promised a callback or a reply time: the template can't
make one.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, idnv

TOPICS = (
    "rent", "lease", "noise", "parking", "interest_list", "application", "accommodation",
    "person", "other",
)  # fmt: skip
# Messages that need no text of their own: the topic is the message.
NO_TEXT_NEEDED = ("interest_list",)
TOPIC_WORDS = {
    "interest_list": "your name for the interest list",
    "application": "a message about your application",
    "accommodation": "your request",
    "rent": "a message about your rent",
    "lease": "a message about your lease",
    "noise": "a message about the noise",
    "parking": "a message about parking",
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
        "apartment": "",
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
    """'Shall I pass a message about the noise to the office for Lena Fischer, on three one
    two, five five five, zero one five five'."""
    q = f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the office for {msg['name']}"
    if msg["phone"] and not msg["phone_from_caller_id"]:
        q += f", on {idnv.spell_phone(msg['phone'])}"
    return q


def missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"] and msg["topic"] not in NO_TEXT_NEEDED:
        return "what the message is"
    return ""


def message_state(conv) -> str:
    msg = message(conv)
    gap = missing(msg)
    nxt = (
        f"Ask for {gap}, then call take_message with it."
        if gap
        else "Wait for the answer to passing the message on. A yes or an 'okay' is agreement. 'Hmm' or a question back: call take_message with caller_confirmed='false' and ask the question it gives."
    )
    lines = [
        f"Task: a message for the office ({msg['topic'].replace('_', ' ')})",
        "Name: " + (msg["name"] or "not given"),
        "Building and apartment: " + (msg["apartment"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
