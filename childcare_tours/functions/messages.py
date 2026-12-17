"""Messages for the director: topics, the readback and the call-state block.

Absences, questions about a child already enrolled, billing, and callers who want a person all
leave a message. It is saved on a yes to one question naming the topic and the caller.
Nobody is promised a callback or a reply time: the template can't make one. Pickup changes and
questions about where a child is never go here: they go to flag_child_safety.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, contact

TOPICS = ("absence", "enrolled_child", "billing", "person", "other")
TOPIC_WORDS = {
    "absence": "an absence message",
    "enrolled_child": "a message about your child",
    "billing": "a billing message",
    "person": "a message",
    "other": "a message",
}
READBACK_KEY = "message"
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call take_message again with "
    "caller_confirmed='true'."
)


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def fresh(topic: str = "other") -> dict:
    return {
        "topic": topic if topic in TOPICS else "other",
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


def question(msg: dict) -> str:
    """'Shall I pass an absence message to the director for Jenna Walsh, on ...'."""
    return (
        f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the director for {msg['name']}"
        f"{contact.on_number(msg)}"
    )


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
            "Wait for the answer to passing the message on. A yes or an acknowledgement ('okay', 'sure') is a "
            "yes: call take_message with caller_confirmed='true'. A hedge or a question back: "
            "answer or wait, then call take_message with caller_confirmed='false' and ask the "
            "question it gives."
        )
    lines = [
        f"Task: a message for the director ({msg['topic']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact.say_contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
