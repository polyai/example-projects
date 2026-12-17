from _gen import *  # <AUTO GENERATED>
from functions import api_client, consultations, dates, idnv
from functions.handoff import handoff
from functions.messages import (
    CONNECTED,
    READBACK_KEY,
    TOPICS,
    message_fields,
    message_question,
    message_request,
    message_state,
    missing,
)

MAX_UNCLEAR_PHONE = 3
ON_YES = "On a yes or an 'okay', call take_message again with caller_confirmed='true'."


@func_description(
    "Save a message for the team, or an urgent note. Call it whenever the caller gives or corrects their name, number or message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '7205550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "topic",
    "One of: treatment_booking, aftercare, billing, urgent, other. Empty if unchanged.",
)
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty if not given."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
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
    if msg["saved"] and msg["topic"] != "urgent":
        return "The message is already saved; don't save it again. Ask if there's anything else."

    name = " ".join(str(name or "").split())
    if name and name.lower() not in ("na", "none", "unknown"):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    wanted = str(topic or "").strip().lower()
    if wanted in TOPICS:
        msg["topic"] = wanted
    text = " ".join(str(message or "").split())
    if text and text.lower() not in ("na", "none"):
        msg["text"] = text
    if not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if idnv.is_valid_phone(digits):
            msg["phone"], msg["phone_from_caller_id"] = digits, False
        else:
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
                "for the full number, including the area code. Then call take_message "
                f"again with whatever they say, even if it's the same.\n\n{message_state(conv)}"
            )
    calling = conv.state.caller_phone or ""  # the caller ID, read by idnv.read_phone
    if not msg["phone"] and msg["name"] and idnv.is_valid_phone(calling):
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    conv.state.message = msg

    gap = missing(msg)
    if gap:
        return f"Saved so far. Ask for {gap}, then call take_message with it.\n\n{message_state(conv)}"

    if msg["topic"] == "urgent":
        # Danger: the caller has been told to go to the emergency room or call the emergency number. The note is
        # flagged at once, with no question; the number they gave is read back with it
        # so they can correct it.
        if msg["saved"] == dict(message_fields(msg)):
            return "Already flagged; don't flag it again. Repeat the safety step."
        return _save(conv, msg)

    question = message_question(msg)
    fields = message_fields(msg)
    if not consultations.readback_is_current(conv, READBACK_KEY, fields):
        changed, mode = consultations.readback_changes(conv, READBACK_KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = consultations.ask_yes_no(
            question, f"the message: {extra}" if extra else ""
        )
        return f"NOT SAVED YET. {ask} {ON_YES}\n\n{message_state(conv)}"
    if not consultations.is_true(caller_confirmed):
        return consultations.ask_again(question, ON_YES)

    return _save(conv, msg)


def _save(conv, msg: dict):
    try:
        api_client.save_message(
            conv,
            {
                "topic": msg["topic"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
                "urgent": msg["topic"] == "urgent",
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
    msg["saved"] = dict(message_fields(msg))
    conv.state.message = msg
    consultations.forget_readback(conv, READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["topic"])
    if msg["topic"] == "urgent":
        under = (
            f", under {idnv.spell_phone(msg['phone'])}"
            if msg["phone"] and not msg["phone_from_caller_id"]
            else ""
        )
        told = (
            "flagged as urgent and the provider on call has been texted"
            if CONNECTED
            else "flagged as urgent for the team"
        )
        never = (
            ""
            if CONNECTED
            else " Do NOT say the provider or injector knows, has been told, will be notified, "
            "alerted, or will call."
        )
        return (
            f"Flagged. Tell the caller ONLY that it has been {told}{under}, then repeat the "
            f"safety advice you gave them ({consultations.emergency_number(conv)}, or the nearest "
            f"emergency room now).{never} If "
            "they correct the number, call take_message again with it."
        )
    conv.exit_flow()
    return (
        'SAVED. Say: "Your message is with the team." Then ask if there\'s anything else. Never '
        "promise when, or whether, anyone will call back."
    )
