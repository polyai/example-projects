"""Messages for the sales team: topics, the yes-or-no question and the call state.

Financing questions, an offer on a car, a caller who wants a person, and anything else the
sales team must answer leave a message. It is saved on a clear yes to one question naming the
message and the caller. Nobody is promised a callback or a reply time: the template can't make
one.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, contact

TOPICS = ("financing", "offer", "deposit", "person", "other")
TOPIC_WORDS = {
    "financing": "a message to the finance manager",
    "offer": "your offer to the sales manager",
    "deposit": "a message to the sales team about holding the car",
    "person": "a message to the sales team",
    "other": "a message to the sales team",
}
BAD_TOPIC = (
    "topic must be one of: financing, offer, deposit, person, other. Pick the one that fits, "
    "then call again."
)
READBACK_KEY = "message"
ON_YES = "When they agree, call take_message again with caller_confirmed='true'."


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def topic_key(value) -> str:
    """One of TOPICS (case-insensitive exact match); '' for anything else."""
    text = str(value or "").strip().lower()
    return text if text in TOPICS else ""


def fresh(topic: str = "other") -> dict:
    return {
        "topic": topic_key(topic) or "other",
        "text": "",
        "ref": "",
        **contact.fresh(),
    }


def request(conv) -> dict:
    msg = conv.state.message
    return {**fresh(), **msg} if isinstance(msg, dict) else fresh()


def save(conv, msg: dict) -> None:
    conv.state.message = msg


def missing(conv, msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return contact.ask_number(conv)
    if not msg["text"]:
        return "what the message is"
    return ""


def question(conv, msg: dict) -> str:
    """'Shall I pass a message to the finance manager for Dana Price, on ...'."""
    return f"Shall I pass {TOPIC_WORDS[msg['topic']]} for {msg['name']}{contact.on_number(msg)}"


def fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("topic", msg["topic"]),
        ("name", msg["name"]),
        ("contact", contact.say_contact(msg)),
        ("text", msg["text"]),
    ]


def state(conv) -> str:
    msg = request(conv)
    gap = missing(conv, msg)
    if msg["ref"]:
        nxt = "The message is saved. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call take_message with it."
    else:
        nxt = (
            "Wait for the caller's answer to passing the message on, then call take_message "
            "with caller_confirmed set from it."
        )
    lines = [
        f"Task: a message for the sales team ({msg['topic']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact.say_contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
