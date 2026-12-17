"""Messages for someone at the firm: who it's for, what it needs, urgency, its question and
its state. Shared by start_message and take_message.

- Who it's for: the person in the `team_info` attribute who handles that kind of work, by first
  name. A name that isn't in the team line is asked about again. With a blank team line, every
  message goes to "the team".
- Urgent: a filing or payment due within two business days, or a notice to answer within ten
  days. The model sets the `urgent` boolean from the caller's words; the code uses it as passed.
- No reply time is promised: when the firm replies is its own standard, not the template's.
- Long digit runs (a Social Security, bank or card number) are taken out of the message.
"""

import re

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv

KEY = "message"
DEFAULT_RECIPIENT = "the team"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call take_message again with "
    "caller_confirmed='true'."
)
LONG_NUMBER = re.compile(r"\d(?:[\s-]*\d){6,}")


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
        "urgent": False,
        "numbers_removed": False,
        "phone_unclear": 0,
        "saved": False,
    }


def message(conv) -> dict:
    msg = conv.state.firm_message
    return {**new_message(), **msg} if isinstance(msg, dict) else new_message()


def save(conv, msg: dict) -> None:
    conv.state.firm_message = msg


def team(conv) -> str:
    return dates.attr(conv, "team_info")


def recipient(conv, value) -> tuple[str, bool]:
    """The first name of the person it's for, and whether the team line names them. With no
    team line, everything goes to the team."""
    if not team(conv):
        return DEFAULT_RECIPIENT, True
    said = " ".join(str(value or "").split())
    if dates.blank(said):
        return "", False
    first = said.split()[0].strip(",.'").capitalize()
    names = {w.strip(",.;:()'\"").lower() for w in team(conv).split()}
    known = first.lower() in names
    return first, known


def clean_text(text: str) -> tuple[str, bool]:
    cleaned = LONG_NUMBER.sub("[number removed]", text)
    return cleaned, cleaned != text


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
        ("urgent", "urgent" if msg["urgent"] else ""),
    ]


def question(msg: dict) -> str:
    """'Shall I pass your urgent message to the team for Jane Smith, on three one five, nine
    nine six, nine two two zero'."""
    q = f"Shall I pass your {'urgent ' if msg['urgent'] else ''}message to {msg['recipient']} for {msg['name']}"
    if msg["phone"] and not msg["phone_from_caller_id"]:
        q += f", on {idnv.spell_phone(msg['phone'])}"
    return q


def missing(msg: dict) -> str:
    if not msg["recipient"]:
        return "who the message is for"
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
        f"Ask only for {gap}, then call take_message with it."
        if gap
        else "Wait for the answer to passing the message on. A yes or an acknowledgement ('okay', 'sure') is a "
        "yes: call take_message with caller_confirmed='true'. A hedge or a question back: "
        "answer or wait, then call take_message with caller_confirmed='false' and ask the "
        "question it gives."
    )
    lines = [
        "Task: a message for "
        + (msg["recipient"] or "someone at the firm (not chosen yet)"),
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
        "Urgent: " + ("yes" if msg["urgent"] else "no"),
    ]
    return confirm.call_state(lines, nxt)
