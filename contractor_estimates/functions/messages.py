"""Messages for the office or the project manager: what a message needs, its yes-or-no
question and its state.

Shared by start_message and take_message. Messages are read during office hours; nobody is
promised a callback.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, idnv

RECIPIENTS = {"office": "the office", "project_manager": "your project manager"}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = "When the caller agrees (a yes or an 'okay'), call take_message again with caller_confirmed='true'."


@func_description("[UTIL] Office message helpers, not callable directly")
def messages(conv: Conversation):
    return "Office message helpers module."


def recipient_of(value) -> str:
    """One of RECIPIENTS as the model passed it (case-insensitive); "" for anything else."""
    text = str(value or "").strip().lower()
    return text if text in RECIPIENTS else ""


def bad_recipient(value) -> str:
    """What to fix when a non-empty for_whom isn't one of RECIPIENTS; "" otherwise."""
    text = str(value or "").strip().lower()
    if (
        text
        and text not in ("-", "none", "null", "n/a", "na")
        and text not in RECIPIENTS
    ):
        return (
            f"for_whom must be one of: {', '.join(RECIPIENTS)}. Pick the one that fits, then "
            "call again."
        )
    return ""


def new_message(for_whom: str = "office") -> dict:
    return {
        "for_whom": for_whom if for_whom in RECIPIENTS else "office",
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
        ("for_whom", msg["for_whom"]),
        ("name", msg["name"]),
        ("contact", contact(msg)),
        ("text", msg["text"]),
    ]


def question(msg: dict) -> str:
    """'Shall I pass a message to your project manager for Maya Collins, on six one four, five
    five five, zero one six three'."""
    q = f"Shall I pass a message to {RECIPIENTS[msg['for_whom']]} for {msg['name']}"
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
        f"Task: a message for {RECIPIENTS[msg['for_whom']]}",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
