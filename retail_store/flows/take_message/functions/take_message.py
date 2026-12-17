from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, idnv
from functions.handoff import required_handoff

TOPICS = (
    "special_order",
    "product_question",
    "staff",
    "complaint",
    "injury",
    "manager",
    "other",
)
TOPIC_WORDS = {
    "special_order": "a special-order message",
    "product_question": "a message about your question",
    "staff": "a message",
    "complaint": "a message about your complaint",
    "manager": "a message",
    "other": "a message",
}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = "When the caller agrees, call take_message again with all of it and caller_confirmed='true'."


def new_message(topic: str = "other") -> dict:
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
    return dict(msg) if isinstance(msg, dict) else new_message()


def _contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(msg["phone"])


def message_fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("topic", msg["topic"]),
        ("name", msg["name"]),
        ("contact", _contact(msg)),
        ("text", msg["text"]),
    ]


def message_question(msg: dict) -> str:
    """'Shall I pass a special-order message to the store team for Kevin Lund, on six one two,
    five five five, zero one four four'. A product that hurt someone is flagged as urgent."""
    if msg["topic"] == "injury":
        question = (
            f"Shall I flag this as urgent for the store manager, for {msg['name']}"
        )
    else:
        question = f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the store team for {msg['name']}"
    if msg["phone"] and not msg["phone_from_caller_id"]:
        question += f", on {idnv.spell_phone(msg['phone'])}"
    return question


def _missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"]:
        return "what the message is"
    return ""


def message_state(conv) -> str:
    msg = message_request(conv)
    missing = _missing(msg)
    nxt = (
        f"Ask for {missing}, then call take_message with it."
        if missing
        else "Wait for the caller's answer to the message question, then call take_message "
        "with caller_confirmed set from it."
    )
    lines = [
        f"Task: a message for the store team ({msg['topic']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (_contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)


@func_description(
    "Save a message for the store team. Call it whenever the caller gives or corrects their name, number or message; it gives you the yes-or-no question, and saves the message when called again after a clear yes. Pass all of it on every call."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given yet.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '6125550144'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "topic",
    "One of: special_order, product_question, staff, complaint, injury, manager, other. 'injury' when a product hurt someone or a product is a safety risk.",
)
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty if not given yet."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'go ahead'), is agreement. 'Hmm', a question back, a change or silence: 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    topic: str,
    message: str,
    caller_confirmed: str,
):
    msg = message_request(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."

    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    wanted = str(topic or "").strip().lower()
    if wanted and wanted not in TOPICS:
        return f"topic must be one of: {', '.join(TOPICS)}. Call take_message again with one."
    if wanted and msg["topic"] != "injury":
        msg["topic"] = wanted
    text = " ".join(str(message or "").split())
    if not dates.blank(text):
        msg["text"] = text
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if not digits and not idnv.digits_of(phone_number):
            return (
                "phone_number must be the digits the caller said, e.g. '6125550144' (empty for "
                "the number they're calling from). Call take_message again with the digits."
            )
        if digits:
            msg["phone"], msg["phone_from_caller_id"] = digits, False
        elif idnv.digits_of(phone_number):
            msg["phone_unclear"] += 1
            conv.state.message = msg
            if msg["phone_unclear"] >= MAX_UNCLEAR_PHONE:
                return required_handoff(
                    conv,
                    "MESSAGE_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to the "
                    "store team. One moment please.",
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
    if not confirm.readback_is_current(conv, READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(question, f"the message: {extra}" if extra else "")
        return f"NOT SAVED YET. {ask} {ON_YES}\n\n{message_state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, ON_YES)
    return _save(conv, msg)


def _save(conv, msg: dict):
    urgent = msg["topic"] == "injury"
    try:
        api_client.save_message(
            conv,
            {
                "topic": msg["topic"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
                "urgent": urgent,
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return required_handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't save that just now. Let me put you through to the store team. "
            "One moment please.",
        )
    msg["saved"] = True
    conv.state.message = msg
    confirm.forget_readback(conv, READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["topic"])
    conv.exit_flow()
    done = (
        "I've flagged your message as urgent for the store manager."
        if urgent
        else "Your message is with the store team."
    )
    return (
        f'SAVED: the message is with the store team. Say: "{done}" Then ask if there\'s anything '
        "else. Never say anyone was alerted, or when or whether anyone will call back."
    )
