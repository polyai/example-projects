from _gen import *  # <AUTO GENERATED>
from functions import consults
from functions.handoff import cant_finish


@func_description(
    "Save the caller's email address, or the kind of consultation they chose, once a tool has asked for it (only when the firm's calendar books the consultation). It says what to ask next, and offers the soonest free time as the booking question once it can."
)
@func_parameter(
    "email",
    "Their email written out as an address ('sam.rivera@gmail.com'), only once a tool has asked for it. Interpret what they said: 'at' = @, 'dot' or 'period' = '.', 'dash' or 'hyphen' = '-', 'underscore' = '_', 'plus' = '+', 'double X' = 'xx'; spelled letters, NATO or 'A for Apple' = 'a' (the letter only); 'gmail dot com' = 'gmail.com', 'dot co dot uk' = '.co.uk'; ignore 'all one word' or 'all lowercase'. E.g. 'jay double oh seven at gmail dot com' = 'joo7@gmail.com'. 'none' if they have none or won't give one. Empty if not given.",
)
@func_parameter(
    "consultation_type",
    "Only once a tool has listed the kinds of consultation to choose from: the one the caller chose, as its title from that list or its length as they said it ('30 min meeting', '30 minutes'). Empty otherwise.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check the calendar.", 3), ("One more moment.", 3)],
)
def add_booking_details(
    conv: Conversation, flow: Flow, email: str, consultation_type: str
):
    req = consults.request(conv)
    if req["booked"] and not req["chosen"]:
        return (
            "This consultation is already booked. To change its email, take a message for the "
            f"firm instead.\n\n{consults.state(conv, req)}"
        )
    refused = consults.move_change_refused(req, email, consultation_type)
    if refused:
        return f"{refused}\n\n{consults.state(conv, req)}"
    email_retry = consults.take_email(req, email) if req["email_needed"] else ""
    if consults.email_not_captured(req):
        consults.save(conv, req)
        conv.write_metric(
            "CONSULT_EMAIL_NOT_CAPTURED", "none" if req["no_email"] else "unclear"
        )
        return cant_finish(
            conv,
            "CONSULT_EMAIL_NOT_CAPTURED",
            "I need an email address to book a consultation",
        )
    if email_retry:
        consults.save(conv, req)
        return f"{email_retry}\n\n{consults.state(conv, req)}"
    type_retry = consults.take_type(req, consultation_type)
    if consults.type_not_captured(req):
        consults.save(conv, req)
        conv.write_metric("CONSULT_TYPE_NOT_CAPTURED")
        return cant_finish(
            conv, "CONSULT_TYPE_NOT_CAPTURED", "I'm not sure which consultation to book"
        )
    if type_retry:
        consults.save(conv, req)
        return f"{type_retry}\n\n{consults.state(conv, req)}"
    return consults.next_step(conv, req)
