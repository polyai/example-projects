from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, idnv, messages


@func_description(
    "Save a message for the agency's team. Call it whenever the caller gives or corrects their name or number; it gives you the question to ask, and saves the message when called again after the caller agrees."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '6145550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "details", "Anything they want added to the message, briefly. Empty if nothing."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. A yes, or an acknowledgement in answer to it ('okay', 'sure', 'go ahead'), is agreement. A correction, a question or silence is not: 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    details: str,
    caller_confirmed: str,
):
    msg = messages.message(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."
    said = " ".join(str(name or "").split())
    if not dates.blank(said):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in said.split()
        )
    extra = " ".join(str(details or "").split())
    if not dates.blank(extra) and extra not in msg["details"]:
        msg["details"] = f"{msg['details']} {extra}".strip()
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if idnv.is_valid_phone(digits):
            if digits != msg["phone"]:
                msg["phone"], msg["phone_source"] = digits, "caller"
        else:
            msg["phone_unclear"] += 1
            messages.save(conv, msg)
            if msg["phone_unclear"] >= messages.MAX_UNCLEAR_PHONE:
                conv.exit_flow()
                return (
                    "NOT SAVED: the number couldn't be taken (attempt 3 of 3). Say: \"I'm sorry, "
                    "I couldn't take your number. Please call us back when you're ready, and "
                    "we'll take your message then.\" Then ask if there's anything else."
                )
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of "
                f"{messages.MAX_UNCLEAR_PHONE}): ask for the full number, starting with the area "
                "code. Then call take_message again with whatever they say, even if it's the "
                f"same.\n\n{messages.message_state(conv)}"
            )
    messages.save(conv, msg)

    gap = messages.missing(msg)
    if gap:
        return f"Ask for {gap}, then call take_message with it.\n\n{messages.message_state(conv)}"

    q = messages.question(msg)
    fields = messages.fields(msg)
    if not confirm.readback_is_current(conv, messages.KEY, fields):
        changed, mode = confirm.readback_changes(conv, messages.KEY, fields)
        only = list(changed) if mode == "changes" else None
        return confirm.ask(messages.question(msg, only), messages.ON_YES)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask(q, messages.ON_YES)

    try:
        api_client.save_message(
            conv,
            {
                "topic": msg["topic"],
                "name": msg["name"],
                "phone": msg["phone"],
                "details": msg["details"],
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return (
            "The message couldn't be saved. Say sorry, and ask them to call back later."
        )
    msg["saved"] = True
    messages.save(conv, msg)
    confirm.forget_readback(conv, messages.KEY)
    conv.write_metric("MESSAGE_SAVED", msg["topic"])
    conv.exit_flow()
    return (
        'SAVED: the message is with our team. Say: "Your message is with our team." Then ask if '
        "there's anything else. Never promise when, or whether, anyone will call back."
    )
