from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv, repairs, sms_capability


@func_description(
    "Text the tenant the work order opened on this call. Call it after the caller answers the yes-or-no question about a text, or gives a different number for it."
)
@func_parameter(
    "phone",
    "A different number to text that the caller gave, as digits. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty to use the work order's number.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'sounds good', 'go on'), is agreement. 'Hmm', 'I think so?', a question back, a change or silence: 'false'.",
)
def send_text_confirmation(
    conv: Conversation, flow: Flow, phone: str, caller_confirmed: str
):
    if not sms_capability.ready(conv, repairs.SMS_TEMPLATE):
        return sms_capability.decline(conv)
    req = repairs.request(conv)
    if not req["ticket"]:
        return (
            "There's no work order on this call yet: finish the repair request first."
        )
    if req["texted"]:
        return "The text has already been sent. Ask if there's anything else."
    if str(phone or "").strip() and not dates.blank(phone):
        digits = idnv.read_phone(conv, phone)
        if not digits:
            return (
                "NOT A FULL NUMBER (attempt 1 of 1): ask once for the full mobile number, "
                "then call send_text_confirmation again with whatever they say."
            )
        if digits != req["phone"]:
            conv.state.text_number_changed = True
        req["phone"], req["phone_from_caller_id"] = digits, False
        repairs.save(conv, req)
    q = repairs.text_question(req, spell=bool(conv.state.text_number_changed))
    on_yes = "When the caller agrees (a yes or an 'okay'), call send_text_confirmation with caller_confirmed='true'."
    if conv.state.text_asked_phone != req["phone"]:
        conv.state.text_asked_phone = req["phone"]
        return f"NOT SENT YET. {confirm.ask_yes_no(q)} {on_yes}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, on_yes)
    # The SMS template reads these state variables.
    conv.state.sms_ticket = req["ticket"]
    conv.state.sms_problem = repairs.CATEGORIES[req["category"]]
    conv.state.sms_place = repairs.place(req)
    conv.state.sms_next = req["target"]
    if not sms_capability.send(conv, idnv.to_e164(req["phone"]), repairs.SMS_TEMPLATE):
        conv.write_metric("SMS_FAILED")
        return (
            "The text didn't go through. Say so briefly, never say it was sent, then ask if "
            "there's anything else."
        )
    req["texted"] = True
    repairs.save(conv, req)
    conv.write_metric("TEXT_CONFIRMATION_SENT")
    return (
        'SENT: the work order text is on its way. Say: "The text is on its way." Then ask if '
        "there's anything else. Don't offer it again."
    )
