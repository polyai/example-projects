from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, idnv, messages, urgent
from functions.handoff import cant_finish


@func_description(
    "Save a message for the owner or the team. Call it whenever the caller gives or corrects who it's for, their name, number or message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter(
    "recipient",
    "Exactly 'owner' or 'team' (the team for orders, bookings, work in progress, deliveries and pickup; the owner for everything else). Empty if unchanged.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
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
    recipient: str,
    name: str,
    phone_number: str,
    message: str,
    caller_confirmed: str,
):
    msg = messages.message(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."

    bad = messages.bad_recipient(recipient)
    if bad:
        return bad
    wanted = messages.recipient_of(recipient)
    if wanted:
        msg["recipient"] = wanted
    elif not msg["recipient"]:
        msg["recipient"] = messages.DEFAULT_RECIPIENT
    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    text = " ".join(str(message or "").split())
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
                    conv,
                    "MESSAGE_PHONE_NOT_CAPTURED",
                    "I'm having trouble getting your number",
                )
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of "
                f"{messages.MAX_UNCLEAR_PHONE}): ask for the full number, starting with the "
                "area code. Then call take_message again with whatever they say, even if it's "
                f"the same.\n\n{messages.message_state(conv)}"
            )
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not msg["phone"] and msg["name"] and calling:
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    messages.save(conv, msg)

    gap = messages.missing(msg)
    if gap:
        return f"Saved so far. Ask for {gap}, then call take_message with it.\n\n{messages.message_state(conv)}"

    rep = urgent.report(conv)
    on_flag = bool(rep and rep["flagged"])
    q = messages.question(msg, on_flag)
    fields = messages.fields(msg)
    if not confirm.readback_is_current(conv, messages.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, messages.READBACK_KEY, fields)
        msg["heard_contact"] = messages.contact(msg)
        messages.save(conv, msg)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(q, f"the message: {extra}" if extra else "")
        return (
            f"NOT SAVED YET. {ask} {messages.ON_YES}\n\n{messages.message_state(conv)}"
        )
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, messages.ON_YES, "take_message")

    record = {
        "recipient": msg["recipient"],
        "name": msg["name"],
        "phone": msg["phone"],
        "message": msg["text"],
    }
    try:
        if on_flag:
            api_client.add_to_flag(conv, record)
        else:
            api_client.save_message(conv, record)
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return cant_finish(conv, "API_ERROR", "I couldn't save that just now")
    msg["saved"] = True
    messages.save(conv, msg)
    confirm.forget_readback(conv, messages.READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["recipient"])
    conv.exit_flow()
    if on_flag:
        said = "I've added that to the urgent flag for the owner."
    else:
        said = f"Your message is with {messages.RECIPIENTS[msg['recipient']]['said']}."
    return (
        f'SAVED: Say: "{said}" Then ask if there\'s anything else. Never promise when, or '
        "whether, anyone will call back or reply. If they want to change or add to the message, "
        "call start_message; it takes a follow-up. Never say a message was changed or updated "
        "unless take_message says so."
    )
