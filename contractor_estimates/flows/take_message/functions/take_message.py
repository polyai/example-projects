from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, idnv, messages
from functions.handoff import transfer


@func_description(
    "Save a message for the office or the project manager. Call it whenever the caller gives or corrects their name, number or message; it gives you the yes-or-no question, and saves the message when called again once the caller agrees."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '6145550163'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter("for_whom", "'project_manager' or 'office'. Empty if unchanged.")
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty if not given."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'sounds good', 'go on'), is agreement. 'Hmm', 'I think so?', a question back, a change or silence: 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    for_whom: str,
    message: str,
    caller_confirmed: str,
):
    msg = messages.message(conv)
    if msg["saved"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."

    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    bad = messages.bad_recipient(for_whom)
    if bad:
        return bad
    wanted = messages.recipient_of(for_whom)
    if wanted:
        msg["for_whom"] = wanted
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
                return transfer(
                    conv,
                    "MESSAGE_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the office. One moment please.",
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
        return (
            f"Saved so far. Ask for {gap}, then call take_message with it.\n\n"
            f"{messages.message_state(conv)}"
        )

    q = messages.question(msg)
    fields = messages.fields(msg)
    if not confirm.readback_is_current(conv, messages.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, messages.READBACK_KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(q, f"the message: {extra}" if extra else "")
        return (
            f"NOT SAVED YET. {ask} {messages.ON_YES}\n\n{messages.message_state(conv)}"
        )
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, messages.ON_YES, "take_message")

    try:
        api_client.save_message(
            conv,
            {
                "for_whom": msg["for_whom"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return transfer(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't save that just now. Let me put you through to the office. One "
            "moment please.",
        )
    msg["saved"] = True
    messages.save(conv, msg)
    confirm.forget_readback(conv, messages.READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["for_whom"])
    conv.exit_flow()
    who = messages.RECIPIENTS[msg["for_whom"]]
    return (
        f'SAVED: Say: "Your message is with {who}; messages are read during office hours." Then '
        "ask if there's anything else. Never promise when, or whether, anyone will call back."
    )
