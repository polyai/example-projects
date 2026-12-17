"""Messages for someone at the firm: who it's for, what it needs, its question and its state.

Shared by start_message and take_message. The firm reads messages in office hours; nobody is
promised a callback. A message about danger, a protective order, an ICE detention or a hearing
within 48 hours is never taken as a message: it goes to the urgent path (start_urgent).
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv

KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call take_message again with "
    "caller_confirmed='true'."
)
ROLES = {
    "immigration_attorney": "the immigration attorney",
    "family_attorney": "the family attorney",
    "employment_attorney": "the employment attorney",
    "paralegal": "the paralegal",
    "office": "the office",
}
URGENT_LINE = (
    "If anyone may be in danger, call start_urgent now with danger_now='true'; for a "
    "protective order, an ICE detention or a hearing within 48 hours, call start_urgent."
)


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def new_message() -> dict:
    return {
        "recipient": "",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "text": "",
        "phone_unclear": 0,
        "saved": False,
    }


def message(conv) -> dict:
    msg = conv.state.firm_message
    return {**new_message(), **msg} if isinstance(msg, dict) else new_message()


def save(conv, msg: dict) -> None:
    conv.state.firm_message = msg


def recipient(value) -> str:
    """'the employment attorney', 'the paralegal', 'the office' for a role the model chose, or a
    person's name as said."""
    said = " ".join(str(value or "").split())
    if dates.blank(said):
        return ""
    role = ROLES.get(said.lower())
    if role:
        return role
    return " ".join(w.capitalize() if w.islower() else w for w in said.split())


def contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(msg["phone"])


def fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("recipient", msg["recipient"]),
        ("name", msg["name"]),
        ("contact", contact(msg)),
        ("text", msg["text"]),
    ]


def question(msg: dict) -> str:
    """'Shall I pass your message to the employment attorney, on five one two, five five five,
    zero one seven eight'. The caller's name isn't read back (LESSONS #41)."""
    q = f"Shall I pass your message to {msg['recipient']}"
    if msg["phone"] and not msg["phone_from_caller_id"]:
        q += f", on {idnv.spell_phone(msg['phone'])}"
    return q


def missing(msg: dict) -> str:
    if not msg["recipient"]:
        return "who the message is for"
    if not msg["name"] and not msg["phone"]:
        return "their name and the best number to reach them"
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
        else "Wait for the answer to passing the message on. A yes or an acknowledgement ('okay', "
        "'sure') is a yes: call take_message with caller_confirmed='true'. A hedge or a "
        "question back: answer or wait, then call take_message with caller_confirmed='false' "
        "and ask the question it gives."
    )
    lines = [
        "Task: a message for " + (msg["recipient"] or "someone at the firm"),
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
