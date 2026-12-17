import functions.task_confirmation as confirm
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, orders, takeout_client
from functions.config_utils import get_emergency_number
from functions.transfer_call import _transfer_required as transfer_call

TOPICS = ("reaction", "catering", "complaint", "lost_item", "manager", "other")
TOPIC_WORDS = {
    "catering": "a catering message",
    "complaint": "a message about your order",
    "lost_item": "a message about a lost item",
    "manager": "a message",
    "other": "a message",
}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = "When the caller agrees, call take_message again with caller_confirmed='true'."


def new_message(topic: str = "other") -> dict:
    return {
        "topic": topic if topic in TOPICS else "other",
        "name": "",
        "phone": "",  # E.164
        "phone_said": "",
        "phone_from_caller_id": False,
        "text": "",
        "phone_unclear": 0,
        "saved": False,
    }


def message_request(conv) -> dict:
    msg = conv.state.get("takeout_message")
    return dict(msg) if isinstance(msg, dict) else new_message()


def _contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number they're calling from"
    return msg.get("phone_said") or ""


def message_fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("topic", msg["topic"]),
        ("name", msg["name"]),
        ("contact", _contact(msg)),
        ("text", msg["text"]),
    ]


def message_question(msg: dict) -> str:
    """'Shall I pass a message about your order to the manager for Sam Castillo, on six one
    four, five five five, zero one three three'."""
    question = (
        f"Shall I pass {TOPIC_WORDS[msg['topic']]} to the manager for {msg['name']}"
    )
    if msg["phone"] and not msg["phone_from_caller_id"]:
        question += f", on {msg['phone_said']}"
    return question


def _missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"] and msg["topic"] != "reaction":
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
        f"Task: a message for the manager ({msg['topic']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (_contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)


@func_description(
    "Save a message for the manager, or flag an allergic reaction as urgent. Call it whenever the caller gives or corrects their name, number or message; it gives you the yes-or-no question, and saves the message when called again once the caller agrees. Pass all of it on every call."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '2015550123'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "topic",
    "One of: reaction, catering, complaint, lost_item, manager, other. Empty if unchanged.",
)
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty if not given."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'go ahead'), is agreement. 'Hmm', a question back, a change or silence: 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, passing that on now.", 3), ("Just a moment.", 3)],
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
    off = connector_flows.switched_off(conv, "take_message")
    if off:
        return off
    msg = message_request(conv)
    if msg["saved"] and msg["topic"] != "reaction":
        return "The message is already saved; don't save it again. Ask if there's anything else."

    name = " ".join(str(name or "").split())
    if not orders.blank(name):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    wanted = str(topic or "").strip().lower()
    if wanted in TOPICS and msg["topic"] != "reaction":
        msg["topic"] = wanted
    text = " ".join(str(message or "").split())
    if not orders.blank(text):
        msg["text"] = text
    if str(phone_number or "").strip():
        number = orders.read_phone(conv, phone_number)
        if number:
            orders.set_phone(conv, msg, number, False)
        elif not orders.blank(phone_number):
            msg["phone_unclear"] += 1
            conv.state.takeout_message = msg
            if msg["phone_unclear"] >= MAX_UNCLEAR_PHONE:
                return transfer_call(conv, "phone_number_collection_failed")
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask "
                "for the whole number, starting with the area code. Then call take_message "
                f"again with whatever they say, even if it's the same.\n\n{message_state(conv)}"
            )
    calling = orders.caller_id(conv)
    if not msg["phone"] and msg["name"] and calling:
        orders.set_phone(conv, msg, calling, True)
    conv.state.takeout_message = msg

    missing = _missing(msg)
    if missing:
        return f"Saved so far. Ask for {missing}, then call take_message with it.\n\n{message_state(conv)}"

    if msg["topic"] == "reaction":
        # The caller has been told to call the emergency number. The note is flagged at once, with no
        # yes-or-no question; a number they gave is read back with it so they can correct it.
        if msg["saved"] == dict(message_fields(msg)):
            return (
                "Already flagged; don't flag it again. Repeat: please call "
                f"{get_emergency_number(conv)} now."
            )
        return _save(conv, msg)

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
    try:
        takeout_client.save_message(
            conv,
            {
                "topic": msg["topic"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
                "urgent": msg["topic"] == "reaction",
            },
        )
    except Exception as error:
        conv.log.error("save_message failed", error_type=type(error).__name__)
        return transfer_call(conv, "message_api_fail")
    msg["saved"] = dict(message_fields(msg))
    conv.state.takeout_message = msg
    confirm.forget_readback(conv, READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["topic"])
    if msg["topic"] == "reaction":
        under = (
            f", under {msg['phone_said']}"
            if msg["phone"] and not msg["phone_from_caller_id"]
            else ""
        )
        return (
            "Flagged. Tell the caller, using the words 'flagged as urgent', that the call has been "
            f"flagged as urgent for the team{under}. Never say the manager was told or will call. "
            f"Then repeat: please call {get_emergency_number(conv)} now. If they correct the "
            "number, call take_message again with it."
        )
    conv.exit_flow()
    return (
        "SAVED: the message is with the manager. Say: \"Thanks, I've passed your message to the "
        "manager.\" Then ask if there's anything else. Never promise when, or whether, anyone "
        "will call back."
    )
