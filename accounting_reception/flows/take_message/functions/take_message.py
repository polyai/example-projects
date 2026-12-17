from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, idnv, messages
from functions.handoff import cant_finish

NO_NUMBERS = "We can't take account or ID numbers over the phone, so I left those out."


@func_description(
    "Save a message for someone at the firm. Call it whenever the caller gives or corrects who it's for, their name, number or the message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter(
    "recipient",
    "The first name of who it's for, in lower case, from the team line ('sam'). Pass it on every call. Empty only if not chosen yet.",
)
@func_parameter(
    "caller_name", "The caller's full name as they said it. Empty if not given."
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Empty if none, or if they want the number they're calling from. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "message",
    "The message, briefly, in the caller's words, with no Social Security, bank or card digits. Empty if not given.",
)
@func_parameter(
    "urgent",
    "'true' if a filing or payment is due within two business days, or a notice must be answered within ten days: a filing or payment due 'today', 'tomorrow' or 'this week', or an extension client with new documents (another 1099 or W-2) close to the extended deadline. 'false' if not. The tool uses exactly what you pass; empty keeps the last value.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    recipient: str,
    caller_name: str,
    phone_number: str,
    message: str,
    urgent: str,
    caller_confirmed: str,
):
    msg = messages.message(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."
    flag = str(urgent or "").strip().lower()
    if flag not in ("", "true", "false"):
        return "urgent must be 'true' or 'false'. Work out which from what the caller said, then call again."
    said_phone = " ".join(str(phone_number or "").split())
    if said_phone and not idnv.digits_of(said_phone):
        return (
            "phone_number must be the digits the caller said, e.g. '6145550126' (or empty for "
            "the number they're calling from). Call take_message again with the digits."
        )
    who, known = messages.recipient(conv, recipient)
    if who and not known:
        messages.save(conv, msg)
        return (
            f'{who} isn\'t on the team. Who handles what: "{messages.team(conv)}" Pick the one '
            "person who handles this kind of work, or ask the caller which of them it's for, then "
            f"call take_message again.\n\n{messages.message_state(conv)}"
        )
    if who:
        msg["recipient"] = who
    said = " ".join(str(caller_name or "").split())
    if not dates.blank(said):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in said.split()
        )
    text = " ".join(str(message or "").split())
    if not dates.blank(text):
        msg["text"], removed = messages.clean_text(text)
        msg["numbers_removed"] = msg["numbers_removed"] or removed
    if flag:
        msg["urgent"] = flag == "true"
    if said_phone:  # empty uses the caller ID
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
                f"{messages.MAX_UNCLEAR_PHONE}): ask for the full number, including the "
                "area code. Then call take_message again with whatever they say, even if it's "
                f"the same.\n\n{messages.message_state(conv)}"
            )
    calling = conv.state.caller_phone or ""
    if not msg["phone"] and idnv.is_valid_phone(calling):
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    messages.save(conv, msg)

    gap = messages.missing(msg)
    if gap:
        return (
            f"Saved so far. Ask only for {gap}, then call take_message with it."
            f"\n\n{messages.message_state(conv)}"
        )

    q = messages.question(msg)
    fields = messages.fields(msg)
    if not confirm.readback_is_current(conv, messages.KEY, fields):
        changed, mode = confirm.readback_changes(conv, messages.KEY, fields)
        spoken = (
            "I've updated the message."
            if mode == "changes" and "text" in changed
            else ""
        )
        return confirm.ask_yes_no(
            conv,
            q,
            f"NOT SAVED YET. {messages.ON_YES}\n\n{messages.message_state(conv)}",
            spoken,
        )
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(conv, q, messages.ON_YES)

    try:
        api_client.save_message(
            conv,
            {
                "recipient": msg["recipient"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
                "urgent": msg["urgent"],
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return cant_finish(conv, "API_ERROR", "I couldn't save that just now")
    msg["saved"] = True
    messages.save(conv, msg)
    confirm.forget_readback(conv, messages.KEY)
    conv.write_metric("MESSAGE_SAVED", "urgent" if msg["urgent"] else "standard")
    conv.exit_flow()
    who = msg["recipient"]
    done = f"Your message is with {who}{', marked urgent' if msg['urgent'] else ''}."
    if msg["numbers_removed"]:
        done += f" {NO_NUMBERS}"
    return (
        f'SAVED: the message is with {who}. Say: "{done}" Then ask if there\'s anything else. '
        "Never promise a reply, a callback or when anyone will be in touch."
    )
