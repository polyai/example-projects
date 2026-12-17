"""Messages for the agency's team: topics, what a message needs, its question and its state.

Shared by start_message and take_message. Messages need no verification: other drivers and
callers who can't be verified leave them too, so nothing about a policy is read or said here.
Nobody is promised a callback or a time.
"""

from _gen import *  # <AUTO GENERATED>
from functions import clients, confirm, idnv

KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "When they agree (a yes, or 'okay' or 'sure' in answer), call take_message with "
    "caller_confirmed='true'."
)

TOPICS = {
    "unverified": "your call",
    "coverage_question": "your coverage question",
    "claim_status": "your claim",
    "third_party": "your accident",
    "billing_or_change": "your policy",
    "quote_follow_up": "your quote",
    "other": "your call",
}
PRIVACY_LINE = (
    "I'm not able to share information about anyone's insurance, but I can take a message for "
    "our team."
)


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def new_message(topic: str = "other") -> dict:
    return {
        "topic": topic if topic in TOPICS else "other",
        "name": "",
        "phone": "",
        "phone_source": "",
        "details": "",
        "phone_unclear": 0,
        "saved": False,
    }


def message(conv) -> dict:
    msg = conv.state.agency_message
    return {**new_message(), **msg} if isinstance(msg, dict) else new_message()


def save(conv, msg: dict) -> None:
    conv.state.agency_message = msg


def prepare(conv, topic: str, details: str = "") -> dict:
    """Start a fresh message on this topic (keeps nothing from an earlier one)."""
    msg = new_message(topic)
    msg["details"] = " ".join(str(details or "").split())
    holder = clients.policyholder(conv)
    if holder:
        msg["name"] = (
            f"{holder.get('first_name', '')} {holder.get('last_name', '')}".strip()
        )
    if holder and holder.get("phone"):
        msg["phone"], msg["phone_source"] = holder["phone"], "policy"
    elif idnv.is_valid_phone(conv.state.caller_phone or ""):  # read by idnv.read_phone
        msg["phone"] = conv.state.caller_phone
        msg["phone_source"] = "caller_id"
    save(conv, msg)
    return msg


def question(msg: dict, changed: list[str] | None = None) -> str:
    """'Shall I pass your message about your accident to our team for Sandra Voss, on six one
    four, five five five, zero one two nine'. The number they're calling from, or the one on
    their policy, isn't read out. After a correction, only what changed."""
    spoken = msg["phone"] and msg["phone_source"] == "caller"
    if changed == ["phone"] and spoken:
        return f"Shall I use {idnv.spell_phone(msg['phone'])} as your number instead"
    if changed == ["name"]:
        return f"Shall I pass it on for {msg['name']} instead"
    q = f"Shall I pass your message about {TOPICS[msg['topic']]} to our team for {msg['name']}"
    if spoken:
        q += f", on {idnv.spell_phone(msg['phone'])}"
    elif msg["phone"] and msg["phone_source"] == "caller_id":
        # Never read out, but named, so the caller can give a better number.
        q += ", to call you back on the number you're calling from"
    return q


def fields(msg: dict) -> list[tuple[str, str]]:
    return [("topic", msg["topic"]), ("name", msg["name"]), ("phone", msg["phone"])]


def missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    return ""


def message_state(conv) -> str:
    msg = message(conv)
    gap = missing(msg)
    nxt = (
        f"Ask for {gap}, then call take_message with it."
        if gap
        else "Wait for their answer to the message question. A yes or an acknowledgement in "
        "answer is agreement: call take_message with caller_confirmed='true'."
    )
    contact = "not given"
    if msg["phone"]:
        contact = {
            "caller_id": "the number they're calling from",
            "policy": "the number on their policy",
        }.get(msg["phone_source"], idnv.spell_phone(msg["phone"]))
    lines = [
        f"Task: a message for the team about {TOPICS[msg['topic']]}",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + contact,
        "Message: " + (msg["details"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
