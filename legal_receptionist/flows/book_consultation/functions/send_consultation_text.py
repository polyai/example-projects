from _gen import *  # <AUTO GENERATED>
from functions import confirm, consults, idnv, sms_capability


@func_description(
    "Text the caller a confirmation of the consultation just booked, or record that they don't want one. Call it with their answer to the text question the booking gave. Only when the booking offered a text."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. For 'Is it safe to text you at this number?', 'true' only if they said it is safe. Otherwise 'false'.",
)
@func_parameter(
    "caller_declined",
    "'true' if they said no, not safe, or don't text. Otherwise 'false'.",
)
def send_consultation_text(
    conv: Conversation, flow: Flow, caller_confirmed: str, caller_declined: str
):
    req = consults.request(conv)
    if not req["booked"]:
        return "No consultation is booked yet, so there's nothing to text."
    if req["text"]:
        return "That's already settled; don't text again or offer it again. Ask if there's anything else."
    if not sms_capability.ready(conv, consults.SMS_TEMPLATE):
        req["text"] = "unavailable"
        consults.save(conv, req)
        conv.exit_flow()
        return (
            f'NOT SENT: texts are off on this line. Say: "{sms_capability.UNAVAILABLE} Your '
            "booking stands.\" Then ask if there's anything else. Never offer a text again."
        )
    if not req.get("text_offered"):
        return (
            "NOT SENT: no text has been offered, so nothing is sent. Never offer a text "
            "yourself. Ask if there's anything else."
        )
    q = consults.text_question(req)
    family = req["area"] == "family"
    if confirm.is_true(caller_declined) and not confirm.is_true(caller_confirmed):
        req["text"] = "declined"
        consults.save(conv, req)
        conv.exit_flow()
        never = " and never offer a text again" if family else ""
        return (
            "NOT SENT: they don't want a text; the booking stands. Say: \"No problem, I won't "
            f"send a text.\" Then ask if there's anything else{never}."
        )
    if not confirm.is_true(caller_confirmed):
        return (
            f'NOT SENT: no answer yet. Ask: "{q}" and wait for the answer. On a yes or an '
            "acknowledgement, call send_consultation_text with caller_confirmed='true'; on a no, "
            "caller_declined='true'."
        )
    req["text_offered"] = False
    consults.save(conv, req)
    consults.set_text_fields(conv, req)
    sent = sms_capability.send(conv, idnv.to_e164(req["phone"]), consults.SMS_TEMPLATE)
    conv.exit_flow()
    if not sent:
        req["text"] = "failed"
        consults.save(conv, req)
        return (
            "NOT SENT: the text failed; the booking stands. Say: \"I'm sorry, I couldn't send "
            "the text just now, but your booking stands.\" Then ask if there's anything else. "
            "Never say it was sent, and don't offer it again."
        )
    req["text"] = "sent"
    consults.save(conv, req)
    conv.write_metric("TEXT_SENT", "consultation")
    return (
        'SENT: the confirmation text is on its way. Say: "Done, the text is on its way." Then '
        "ask if there's anything else. Don't offer it again."
    )
