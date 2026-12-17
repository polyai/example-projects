"""Messages for the team: who they go to, what a message needs, its question and its
state.

Shared by start_message, decline_quote_request and take_message. Billing, invoices, refunds,
complaints and, until transfers are connected (functions/handoff.py), callers who want a person
all leave a message. The task is gated by functions/connector_flows.py. Nobody is promised a callback or a reply time: the template can't keep one.

TEMPLATE: RECIPIENTS is who messages go to and what each handles. Rename or add to it for the
business (a named manager, a department), and keep the tool descriptions in step.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, dates, idnv

RECIPIENTS = {
    "owner": {
        "said": "the owner",
        "handles": "quotes, invoices, billing, complaints, anything else",
    },
    "team": {
        "said": "the team",
        "handles": "orders, bookings, work in progress, deliveries and pickup",
    },
}
DEFAULT_RECIPIENT = "owner"
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call take_message again with "
    "caller_confirmed='true'."
)


@func_description("[UTIL] Message helpers, not callable directly")
def messages(conv: Conversation):
    return "Message helpers module."


def recipient_of(value) -> str:
    """'owner' or 'team' as the model passed it (case-insensitive); '' for anything else."""
    text = str(value or "").strip().lower()
    return text if text in RECIPIENTS else ""


def bad_recipient(value) -> str:
    """What to fix when a non-empty recipient isn't 'owner' or 'team'; "" otherwise."""
    if not dates.blank(value) and not recipient_of(value):
        return "recipient must be 'owner' or 'team'. Pick the one that fits, then call again."
    return ""


def new_message(recipient: str = "") -> dict:
    return {
        "recipient": recipient_of(recipient),
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "text": "",
        "phone_unclear": 0,
        "saved": False,
        "heard_contact": "",
    }


def message(conv) -> dict:
    msg = conv.state.team_message
    return {**new_message(), **msg} if isinstance(msg, dict) else new_message()


def save(conv, msg: dict) -> None:
    conv.state.team_message = msg


def contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number you're calling from"
    return idnv.spell_phone(msg["phone"])


def fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("recipient", msg["recipient"]),
        ("name", msg["name"]),
        ("contact", contact(msg)),
        ("text", msg["text"]),
    ]


def question(msg: dict, on_flag: bool = False) -> str:
    """'Shall I pass a message to the owner for Jane Smith, on three one five, nine nine six,
    nine two two zero'. After an urgent flag the message goes on the flag. A number the
    caller has already heard in a question isn't read out again."""
    if on_flag:
        return f"Shall I add that to the urgent flag for {msg['name']}"
    who = RECIPIENTS[msg["recipient"]]["said"]
    q = f"Shall I pass a message to {who} for {msg['name']}"
    said = contact(msg)
    if said and said != msg.get("heard_contact"):
        q += f", on {said}"
    return q


def missing(msg: dict) -> str:
    if not msg["recipient"]:
        return "who the message is for (the owner, or the team)"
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
    who = RECIPIENTS[msg["recipient"]]["said"] if msg["recipient"] else "not given"
    lines = [
        "Task: a message",
        "For: " + who,
        "Name: " + (msg["name"] or "not given"),
        "Number: "
        + (
            "the caller ID (never ask for a number)"
            if msg["phone_from_caller_id"]
            else (contact(msg) or "not given")
        ),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)


def start(conv, recipient: str, text: str = "") -> str:
    """Open a message and enter the flow. Kept: anything already said on this call."""
    bad = bad_recipient(recipient)
    if bad:
        return bad
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    msg = message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        wanted = recipient_of(recipient)
        if wanted:
            msg["recipient"] = wanted
            save(conv, msg)
        return f"You're already taking this message; carry on with take_message.\n\n{message_state(conv)}"
    fresh = new_message(recipient or "")
    follow_up = msg["saved"]
    if follow_up:
        # A change or addition after a saved message is a follow-up from the same caller.
        for key in ("name", "phone", "phone_from_caller_id"):
            fresh[key] = msg[key]
    if not fresh["recipient"]:
        fresh["recipient"] = DEFAULT_RECIPIENT
    if text:
        fresh["text"] = text
    # The calling number is used without asking (read out only as "the number you're calling
    # from"); a name or number given earlier on the call (an urgent flag) is kept.
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if calling:
        fresh["phone"], fresh["phone_from_caller_id"] = calling, True
    rep = conv.state.urgent
    if isinstance(rep, dict):
        for key in ("name", "phone", "phone_from_caller_id"):
            if rep.get(key):
                fresh[key] = rep[key]
    save(conv, fresh)
    conv.goto_flow("take_message")
    lead = (
        "Their first message is saved; this is a follow-up with the change or addition. "
        if follow_up
        else ""
    )
    return (
        f"{lead}Take a message. If they've already given who it's for, their name, number or the "
        "message, call take_message with it now; otherwise ask for what the NEXT line says. Never "
        f"promise a callback or a reply time.\n\n{message_state(conv)}"
    )
