from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv, stays
from functions.handoff import required_handoff as handoff

REASONS = ("guest_message", "late_cancel_review", "other")
QUESTION = {
    "guest_message": "Shall I pass your message to the front desk",
    "late_cancel_review": "Shall I ask the front desk manager to review the cancellation charge",
    "other": "Shall I pass your message to the front desk",
}
DONE = {
    "guest_message": (
        "Your message is with the front desk. If that person is staying with us, they'll pass "
        "it on."
    ),
    "late_cancel_review": (
        "Your request is with the front desk manager. Your reservation stays as it is for now."
    ),
    "other": "Your message is with the front desk.",
}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call take_message again with "
    "caller_confirmed='true'."
)


def message_request(conv) -> dict:
    msg = conv.state.message
    if not isinstance(msg, dict):
        msg = {
            "reason": "other",
            "name": "",
            "phone": "",
            "phone_from_caller_id": False,
            "text": "",
            "phone_unclear": 0,
            "saved": False,
        }
    return dict(msg)


def _contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(msg["phone"])


def message_fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("reason", msg["reason"]),
        ("name", msg["name"]),
        ("contact", _contact(msg)),
        ("text", msg["text"]),
    ]


def message_question(msg: dict) -> str:
    """'Shall I pass your message to the front desk, on nine one two, five five five, zero one
    nine nine'."""
    question = QUESTION[msg["reason"]]
    if msg["phone"] and not msg["phone_from_caller_id"]:
        question += f", on {idnv.spell_phone(msg['phone'])}"
    return question


def _missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"] and msg["reason"] != "late_cancel_review":
        return "what the message is"
    return ""


def message_state(conv) -> str:
    msg = message_request(conv)
    missing = _missing(msg)
    nxt = (
        f"Ask for {missing}, then call take_message with it."
        if missing
        else "Wait for the answer to saving the message. A yes or an acknowledgement ('okay', 'sure') is a yes: "
        "call take_message with caller_confirmed='true'. A hedge or a question back: answer "
        "or wait, then call take_message with caller_confirmed='false' and ask the question "
        "it gives."
    )
    lines = [
        f"Task: take a message ({msg['reason']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (_contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return stays.call_state(conv, lines, nxt)


@func_description(
    "Save a message for the front desk. Call it whenever the caller gives or corrects their name, number or message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '3159969220'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "reason", "One of: guest_message, late_cancel_review, other. Empty if unchanged."
)
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty if not given."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    reason: str,
    message: str,
    caller_confirmed: str,
):
    msg = message_request(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."

    name = " ".join(str(name or "").split())
    if name and not stays.blank(name):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    wanted = str(reason or "").strip().lower()
    if wanted in REASONS:
        msg["reason"] = wanted
    text = " ".join(str(message or "").split())
    if text and not stays.blank(text):
        msg["text"] = text
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            msg["phone"], msg["phone_from_caller_id"] = digits, False
        elif not stays.blank(phone_number):
            msg["phone_unclear"] += 1
            conv.state.message = msg
            if msg["phone_unclear"] >= MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "MESSAGE_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the front desk. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask "
                "for the whole number, starting with the area code. Then call take_message "
                f"again with whatever they say, even if it's the same.\n\n{message_state(conv)}"
            )
    calling = idnv.normalize_phone(conv.state.caller_phone)
    if not msg["phone"] and msg["name"] and idnv.is_valid_phone(calling):
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    conv.state.message = msg

    missing = _missing(msg)
    if missing:
        return f"Saved so far. Ask for {missing}, then call take_message with it.\n\n{message_state(conv)}"

    question = message_question(msg)
    fields = message_fields(msg)
    if not stays.readback_is_current(conv, READBACK_KEY, fields):
        stays.readback_changes(conv, READBACK_KEY, fields)
        return f"NOT SAVED YET. {stays.ask_yes_no(question)} {ON_YES}\n\n{message_state(conv)}"
    if not stays.is_true(caller_confirmed):
        return stays.ask_again(question, ON_YES, "take_message")

    try:
        api_client.save_message(
            conv,
            {
                "reason": msg["reason"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
                "reservation_id": conv.state.late_cancel_reservation_id or "",
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't save that just now. Let me put you through to the front desk. "
            "One moment please.",
        )
    msg["saved"] = True
    conv.state.message = msg
    stays.forget_readback(conv, READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["reason"])
    conv.exit_flow()
    return (
        f'SAVED: the message is with the front desk. Say: "{DONE[msg["reason"]]}" Then ask if '
        "there's anything else. Never promise when, or whether, anyone will call back."
    )
