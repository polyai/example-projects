from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, contact, dates, messages
from functions.handoff import required_handoff as handoff


@func_description(
    "Save a message for the office team. Call it whenever the caller gives or corrects their name, number or message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A phone number the caller gave THIS time, as digits, e.g. '2015550123'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "use_calling_number",
    "'true' if the caller said to use the number they're calling from. Otherwise 'false'.",
)
@func_parameter(
    "topic",
    "One of: student, absence, billing, teacher, complaint, person, other. Empty if unchanged.",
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
    use_calling_number: str,
    topic: str,
    message: str,
    caller_confirmed: str,
):
    msg = messages.request(conv)
    if msg["ref"]:
        return "The message is already saved; don't save it again. Ask if there's anything else."
    contact.take_name(msg, name)
    wanted = str(topic or "").strip().lower()
    if wanted in messages.TOPICS:
        msg["topic"] = wanted
    text = " ".join(str(message or "").split())
    if not dates.blank(text):
        msg["text"] = text
    misses = contact.take_phone(conv, msg, phone_number, use_calling_number)
    messages.save(conv, msg)
    if misses >= contact.MAX_UNCLEAR_PHONE:
        return handoff(
            conv,
            "MESSAGE_PHONE_NOT_CAPTURED",
            "Sorry, I'm having trouble getting your number. Let me put you through to the office. "
            "One moment, please.",
        )
    if misses:
        return (
            f"{contact.unclear_line(misses, 'take_message')}\n\n{messages.state(conv)}"
        )
    gap = messages.missing(conv, msg)
    if gap:
        return f"Saved so far. Ask for {gap}, then call take_message with it.\n\n{messages.state(conv)}"

    question = messages.question(msg)
    fields = messages.fields(msg)
    if not confirm.readback_is_current(conv, messages.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, messages.READBACK_KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(question, f"the message: {extra}" if extra else "")
        return f"NOT SAVED YET. {ask} {messages.ON_YES}\n\n{messages.state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, messages.ON_YES)
    try:
        ref = api_client.save_message(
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
            "I'm sorry, I couldn't save that just now. Let me put you through to the office. One "
            "moment, please.",
        )
    msg["ref"] = ref
    messages.save(conv, msg)
    confirm.forget_readback(conv, messages.READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["topic"])
    conv.exit_flow()
    return (
        'SAVED: the message is with the office team. Say: "Your message is with the office '
        "team.\" Then ask if there's anything else. Never promise when, or whether, anyone will "
        "call back."
    )
