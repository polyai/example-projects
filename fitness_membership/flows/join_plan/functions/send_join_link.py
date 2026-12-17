from _gen import *  # <AUTO GENERATED>
from functions import api_client, gym, idnv, sms_capability
from functions.handoff import required_handoff as handoff
from functions.join import (
    MAX_UNCLEAR,
    ON_YES,
    READBACK_KEY,
    ask_to_send,
    contact,
    join_question,
    join_request,
    join_state,
    next_line,
    use_calling_number,
)


@func_description(
    "Text the caller the join link for the plan they chose. Call it whenever they choose a plan, give a number to text, or answer the question. Never take card details."
)
@func_parameter(
    "plan",
    "The plan the caller chose: 'off_peak' or 'anytime'. Empty string if they haven't.",
)
@func_parameter(
    "phone_number",
    "The mobile number the caller gave for the text, as digits, e.g. '3035550135'. Never add or guess digits. Empty string if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def send_join_link(
    conv: Conversation, flow: Flow, plan: str, phone_number: str, caller_confirmed: str
):
    req = join_request(conv)
    if req["sent"]:
        return "The join link is already sent; don't send it again. Ask if there's anything else."
    chosen = gym.parse_plan(plan)
    if chosen:
        req["plan"] = chosen
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_source"] = digits, "given"
        else:
            req["unclear"] += 1
            conv.state.join = req
            if req["unclear"] >= MAX_UNCLEAR:
                return handoff(
                    conv,
                    "JOIN_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the front desk. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {req['unclear']} of {MAX_UNCLEAR}): ask for the "
                "full mobile number, including the area code. Then call send_join_link "
                f"again with whatever they say, even if it's the same.\n\n{join_state(conv)}"
            )
    use_calling_number(conv, req)
    conv.state.join = req
    if not req["plan"] or not req["phone"]:
        return f"NOT SENT YET. {next_line(conv, req)}\n\n{join_state(conv)}"

    question = join_question(req)
    fields = [("plan", req["plan"]), ("contact", contact(req))]
    if not gym.readback_is_current(conv, READBACK_KEY, fields):
        return ask_to_send(conv, req)
    if not gym.is_true(caller_confirmed):
        return gym.ask_again(question, ON_YES, "send_join_link")
    return _send(conv, req)


def _send(conv, req: dict):
    label = gym.plan_label(req["plan"])
    conv.state.join_plan = label
    try:
        api_client.record_join_link(conv, req["plan"], req["phone"])
    except Exception:
        conv.log.error("join link failed to record", exc_info=True)
    # A text counts as sent only when the provider returns a message ID (sms_capability.send).
    if not sms_capability.send(conv, idnv.to_e164(req["phone"]), "join_link"):
        conv.write_metric("SMS_FAILED", "join_link")
        return handoff(
            conv,
            "CANNOT_SEND_SMS",
            "I'm sorry, that text didn't go through. Let me put you through to the front desk. "
            "One moment, please.",
        )
    conv.write_metric("SMS_SENT", "join_link")
    req["sent"] = True
    conv.state.join = req
    gym.forget_readback(conv, READBACK_KEY)
    conv.write_metric("JOIN_LINK_SENT", req["plan"])
    conv.exit_flow()
    return (
        f'Sent. Say: "I\'ve texted you the {label} join link; you can sign up there." If they ask '
        "about the price, answer only from your knowledge base. Don't read the number again, and "
        "never take card details. Then ask if there's anything else."
    )
