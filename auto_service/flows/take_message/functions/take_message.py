import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv
from functions.handoff import transfer as handoff

TOPICS = ("estimate", "billing", "complaint", "other")
TOPIC_WORDS = {
    "estimate": "a message about your estimate",
    "billing": "a billing message",
    "complaint": "your complaint",
    "other": "a message",
}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = "On a yes or an 'okay', call take_message again with caller_confirmed='true'."


def message_request(conv) -> dict:
    msg = conv.state.message
    if not isinstance(msg, dict):
        msg = {
            "topic": "other",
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
        ("topic", msg["topic"]),
        ("name", msg["name"]),
        ("contact", _contact(msg)),
        ("text", msg["text"]),
    ]


def message_question(msg: dict) -> str:
    """'Shall I pass a message about your estimate to the service team for Ada Okafor, on
    seven two zero, five five five, zero one two three'."""
    question = f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the service team for {msg['name']}"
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
        else "Wait for the answer to saving the message. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call take_message with caller_confirmed='false' and ask "
        "the question it gives."
    )
    lines = [
        f"Task: take a message ({msg['topic']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (_contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return shop.call_state(conv, lines, nxt)


@func_description(
    "Save a message for the service team. Call it whenever the caller gives or corrects their name, number or message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter("full_name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '7205550123'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "topic", "One of: estimate, billing, complaint, other. Empty if unchanged."
)
@func_parameter(
    "message",
    "The message, briefly, in the caller's words, with any order number. Empty if not given.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    full_name: str,
    phone_number: str,
    topic: str,
    message: str,
    caller_confirmed: str,
):
    msg = message_request(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."

    name = shop.clean_name(full_name)
    if name:
        msg["name"] = name
    wanted = str(topic or "").strip().lower()
    if wanted and wanted not in TOPICS:
        return f"topic must be one of: {', '.join(TOPICS)}. Call take_message again with one."
    if wanted:
        msg["topic"] = wanted
    text = shop.clean_text(message)
    if text:
        msg["text"] = text
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            msg["phone"], msg["phone_from_caller_id"] = digits, False
        else:
            msg["phone_unclear"] += 1
            conv.state.message = msg
            if msg["phone_unclear"] >= MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "MESSAGE_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the service desk. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask "
                "for the full number, including the area code. Then call take_message "
                f"again with whatever they say, even if it's the same.\n\n{message_state(conv)}"
            )
    calling = conv.state.caller_phone or ""
    if not msg["phone"] and msg["name"] and idnv.is_valid_phone(calling):
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    conv.state.message = msg

    missing = _missing(msg)
    if missing:
        return f"Saved so far. Ask for {missing}, then call take_message with it.\n\n{message_state(conv)}"

    question = message_question(msg)
    fields = message_fields(msg)
    if not shop.readback_is_current(conv, READBACK_KEY, fields):
        changed, mode = shop.readback_changes(conv, READBACK_KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = shop.ask_yes_no(question, f"the message: {extra}" if extra else "")
        return f"NOT SAVED YET. {ask} {ON_YES}\n\n{message_state(conv)}"
    if not shop.is_true(caller_confirmed):
        return shop.ask_again(question, ON_YES)

    try:
        api_client.save_message(
            conv,
            {
                "topic": msg["topic"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't save that just now. Let me put you through to the service "
            "desk. One moment please.",
        )
    msg["saved"] = True
    conv.state.message = msg
    shop.forget_readback(conv, READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["topic"])
    conv.exit_flow()
    return (
        'SAVED. Say: "Thanks, your message is with the service team." Then ask if there\'s '
        "anything else. Never promise when, or whether, anyone will call back."
    )
