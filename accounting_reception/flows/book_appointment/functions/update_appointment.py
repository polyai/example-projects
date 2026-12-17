from _gen import *  # <AUTO GENERATED>
from functions import appointments, confirm
from functions.handoff import cant_finish


@func_description(
    "Save what the caller tells you for the booking: the service, whether they're a new or existing client, how they'd like to meet, their name, the best number to reach them and, when a tool asks for it, their email. Call it whenever the caller gives or corrects any of these. It says what to ask next, and gives the booking question once it can."
)
@func_parameter(
    "service",
    "tax_return_meeting, business_consult or notice_review if the caller changed or named it. Empty if unchanged.",
)
@func_parameter(
    "client_status",
    "'new' or 'existing', from whether the caller said they've worked with us before. Never guess; empty if not said.",
)
@func_parameter(
    "meeting_format",
    "'in_office' (in person), 'video' or 'phone', from how the caller said they'd like to meet. Never guess; empty if not said.",
)
@func_parameter(
    "caller_name", "The caller's full name as they said it. Empty if not given."
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Empty if none, or if they want the number they're calling from. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "email",
    "Their email written out as an address ('sam.rivera@gmail.com'), only once a tool has asked for it. Interpret what they said: 'at' = @, 'dot' or 'period' = '.', 'dash' or 'hyphen' = '-', 'underscore' = '_', 'plus' = '+', 'double X' = 'xx'; spelled letters, NATO or 'A for Apple' = 'a' (the letter only); 'gmail dot com' = 'gmail.com', 'dot co dot uk' = '.co.uk'; ignore 'all one word' or 'all lowercase'. E.g. 'jay double oh seven at gmail dot com' = 'joo7@gmail.com'. 'none' if they have none or won't give one. Empty if not given.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check the calendar.", 3), ("One more moment.", 3)],
)
def update_appointment(
    conv: Conversation,
    flow: Flow,
    service: str,
    client_status: str,
    meeting_format: str,
    caller_name: str,
    phone_number: str,
    email: str,
):
    for name, value, allowed in (
        ("service", service, appointments.SERVICES),
        ("client_status", client_status, appointments.STATUSES),
        ("meeting_format", meeting_format, appointments.FORMAT_WORDS),
    ):
        if appointments.one_of(value, allowed) is None:
            return appointments.must_be(name, allowed)
    req = appointments.request(conv)
    refused = appointments.move_change_refused(req, email=email)
    if refused:
        return f"{refused}\n\n{appointments.state(conv, req)}"
    lead = ""
    new = appointments.norm_service(service)
    if new and new != req["service"]:
        req["service"] = new
        if req["format"] not in appointments.SERVICES[new]["formats"]:
            req["format"] = ""
        req["offered"], req["chosen"], req["fee_said"] = [], None, False
        confirm.forget_readback(conv, appointments.KEY)
    status = appointments.norm_status(client_status)
    if status and status != req["client_status"]:
        req["client_status"] = status
        if req["chosen"] and appointments.october_rule(conv, req):
            req["offered"], req["chosen"] = [], None
    fmt = appointments.norm_format(meeting_format)
    if fmt:
        allowed = (
            appointments.SERVICES[req["service"]]["formats"] if req["service"] else ()
        )
        if not allowed or fmt in allowed:
            req["format"] = fmt
        elif req["service"]:
            req["format"] = ""
            lead = (
                f"Say a {appointments.label(req)} is {appointments.formats_words(req['service'])}, "
                "and ask which they'd prefer; carry on with the booking."
            )
    appointments.take_name(req, caller_name)
    retry = appointments.take_phone(conv, req, phone_number, "update_appointment")
    if retry:
        appointments.save(conv, req)
        if req["phone_unclear"] >= appointments.MAX_UNCLEAR_PHONE:
            return cant_finish(
                conv, "BOOKING_PHONE_NOT_CAPTURED", "I couldn't take your number"
            )
        return f"{retry}\n\n{appointments.state(conv, req)}"
    email_retry = appointments.take_email(req, email) if req["email_needed"] else ""
    if appointments.email_not_captured(req):
        appointments.save(conv, req)
        conv.write_metric(
            "BOOKING_EMAIL_NOT_CAPTURED", "none" if req["no_email"] else "unclear"
        )
        return cant_finish(
            conv,
            "BOOKING_EMAIL_NOT_CAPTURED",
            "I need an email address to book the meeting",
        )
    if email_retry:
        appointments.save(conv, req)
        return f"{email_retry}\n\n{appointments.state(conv, req)}"
    return appointments.next_step(conv, req, lead)
