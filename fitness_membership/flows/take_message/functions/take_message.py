from _gen import *  # <AUTO GENERATED>
from functions import api_client, gym, idnv, messages
from functions.handoff import required_handoff as handoff


@func_description(
    "Save a message for the club team. Call it whenever the caller gives or corrects their name, number or message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter(
    "full_name", "The caller's name as they said it. Empty string if not given."
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '3035550135'. Never add or guess digits. Empty string if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty string if not given."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    full_name: str,
    phone_number: str,
    message: str,
    caller_confirmed: str,
):
    msg = messages.message_request(conv)
    if msg["saved"]:
        return "The message is already passed on; don't save it again. Ask if there's anything else."

    name = " ".join(str(full_name or "").split())
    if name and name.lower() not in ("na", "none", "unknown"):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    text = " ".join(str(message or "").split())
    if text and text.lower() not in ("na", "none"):
        msg["text"] = text
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            msg["phone"], msg["phone_from_caller_id"] = digits, False
        else:
            msg["phone_unclear"] += 1
            conv.state.message = msg
            if msg["phone_unclear"] >= messages.MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "MESSAGE_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the front desk. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of "
                f"{messages.MAX_UNCLEAR_PHONE}): ask for the full number, including the "
                "area code. Then call take_message again with whatever they say, even if it's the "
                f"same.\n\n{messages.message_state(conv)}"
            )
    calling = conv.state.caller_phone or ""
    if not msg["phone"] and msg["name"] and idnv.is_valid_phone(calling):
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    conv.state.message = msg

    gap = messages.missing(msg)
    if gap:
        return (
            f"Saved so far. Ask for {gap}, then call take_message with it."
            f"\n\n{messages.message_state(conv)}"
        )

    question = messages.message_question(msg)
    fields = messages.message_fields(msg)
    if not gym.readback_is_current(conv, messages.READBACK_KEY, fields):
        changed, mode = gym.readback_changes(conv, messages.READBACK_KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = gym.ask_yes_no(question, f"the message: {extra}" if extra else "")
        return (
            f"NOT SAVED YET. {ask} {messages.ON_YES}\n\n{messages.message_state(conv)}"
        )
    if not gym.is_true(caller_confirmed):
        return gym.ask_again(question, messages.ON_YES, "take_message")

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
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't save that just now. Let me put you through to the front desk. "
            "One moment please.",
        )
    msg["saved"] = True
    conv.state.message = msg
    gym.forget_readback(conv, messages.READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["topic"])
    conv.exit_flow()
    flagged = " as urgent" if urgent else ""
    return (
        f"SAVED: the message is with the club team{flagged}. Say: \"Thanks, I've passed that to "
        f"the club team{flagged}.\" Then ask if there's anything else. Never promise when, or "
        "whether, anyone will call back."
    )
