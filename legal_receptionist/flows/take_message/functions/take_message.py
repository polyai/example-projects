from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, idnv, messages
from functions.handoff import cant_finish


@func_description(
    "Save a message for someone at the firm. Call it whenever the caller gives or corrects who it's for, their name, number or the message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter(
    "recipient",
    "Who it's for: 'immigration_attorney', 'family_attorney', 'employment_attorney', 'paralegal' (billing, invoices, documents, intake) or 'office' (the front desk, anyone at the firm); or a person's name as the caller said it. Empty if unchanged.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty if not given."
)
@func_parameter(
    "is_urgent",
    "'true' if the message is about danger, threats or violence, a protective order, an ICE detention or a hearing within 48 hours. Otherwise 'false'.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    recipient: str,
    name: str,
    phone_number: str,
    message: str,
    is_urgent: str,
    caller_confirmed: str,
):
    msg = messages.message(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."
    text = " ".join(str(message or "").split())
    if confirm.is_true(is_urgent):
        conv.exit_flow()
        return (
            f"NOT SAVED: this is urgent, so it's never taken as a message. {messages.URGENT_LINE} "
            "Never promise a callback."
        )
    who = messages.recipient(recipient)
    if who:
        msg["recipient"] = who
    said = " ".join(str(name or "").split())
    if not dates.blank(said):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in said.split()
        )
    if not dates.blank(text):
        msg["text"] = text
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            msg["phone"], msg["phone_from_caller_id"] = digits, False
        else:
            msg["phone_unclear"] += 1
            messages.save(conv, msg)
            if msg["phone_unclear"] >= messages.MAX_UNCLEAR_PHONE:
                return cant_finish(
                    conv, "MESSAGE_PHONE_NOT_CAPTURED", "I couldn't take your number"
                )
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of "
                f"{messages.MAX_UNCLEAR_PHONE}): ask for the full number, starting with the "
                "area code. Then call take_message again with whatever they say, even if it's "
                f"the same.\n\n{messages.message_state(conv)}"
            )
    calling = idnv.normalize_phone(conv.state.caller_phone or "")
    if not msg["phone"] and idnv.is_valid_phone(calling):
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    messages.save(conv, msg)

    gap = messages.missing(msg)
    if gap:
        return f"Saved so far. Ask for {gap}, then call take_message with it.\n\n{messages.message_state(conv)}"

    q = messages.question(msg)
    fields = messages.fields(msg)
    if not confirm.readback_is_current(conv, messages.KEY, fields):
        changed, mode = confirm.readback_changes(conv, messages.KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(q, f"the message: {extra}" if extra else "")
        return (
            f"NOT SAVED YET. {ask} {messages.ON_YES}\n\n{messages.message_state(conv)}"
        )
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, messages.ON_YES)

    try:
        api_client.save_message(
            conv,
            {
                "recipient": msg["recipient"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return cant_finish(conv, "API_ERROR", "I couldn't save that just now")
    msg["saved"] = True
    messages.save(conv, msg)
    confirm.forget_readback(conv, messages.KEY)
    conv.write_metric("MESSAGE_SAVED", msg["recipient"])
    conv.exit_flow()
    return (
        'SAVED: the message is with the firm. Say: "Your message is with the firm; they read '
        "messages during office hours.\" Then ask if there's anything else. Never promise when, "
        "or whether, anyone will call back."
    )
