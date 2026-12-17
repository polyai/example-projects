from _gen import *  # <AUTO GENERATED>
from functions import dates, visits
from functions.handoff import transfer


@func_description(
    "Save who the visit is for and what the technician should know: the caller's name, the home's street address, the best number to reach them, their email when a tool asks for it, and the problem in their words. Call it whenever the caller gives or corrects any of these. It says what to ask next, and offers a window once it can."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "street_address",
    "The street address of the home, as they said it. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '8165550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "email",
    "Their email written out as an address ('sam.rivera@gmail.com'), only once a tool has asked for it. Interpret what they said: 'at' = @, 'dot' or 'period' = '.', 'dash' or 'hyphen' = '-', 'underscore' = '_', 'plus' = '+', 'double X' = 'xx'; spelled letters, NATO or 'A for Apple' = 'a' (the letter only); 'gmail dot com' = 'gmail.com', 'dot co dot uk' = '.co.uk'; ignore 'all one word' or 'all lowercase'. E.g. 'jay double oh seven at gmail dot com' = 'joo7@gmail.com'. 'none' if they have none or won't give one. Empty if not given.",
)
@func_parameter(
    "problem",
    "What's wrong, in the caller's words, for the technician. Empty if not said.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("Let me see what we have.", 3),
        ("One more moment.", 3),
        ("Still checking.", 3),
    ],
)
def update_contact(
    conv: Conversation,
    flow: Flow,
    name: str,
    street_address: str,
    phone_number: str,
    email: str,
    problem: str,
):
    req = visits.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "This visit is already booked. To change the name, address, number or email on it, take a "
            "message for the office with start_message."
        )
    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        req["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    address = " ".join(str(street_address or "").split())
    if not dates.blank(address):
        req["address"] = address
    text = " ".join(str(problem or "").split())
    if not dates.blank(text):
        req["problem"] = text
    retry = visits.take_phone(conv, req, phone_number)
    email_retry = visits.take_email(req, email) if req["email_needed"] else ""
    visits.save(conv, req)
    if visits.email_not_captured(req):
        conv.write_metric(
            "BOOKING_EMAIL_NOT_CAPTURED", "none" if req["no_email"] else "unclear"
        )
        return transfer(
            conv,
            "BOOKING_EMAIL_NOT_CAPTURED",
            "To book this I'll need an email address for the confirmation, so let me put you "
            "through to the office. One moment please.",
        )
    if retry:
        if req["phone_unclear"] >= visits.MAX_UNCLEAR_PHONE:
            return transfer(
                conv,
                "BOOKING_PHONE_NOT_CAPTURED",
                "Sorry, I'm having trouble getting your number. Let me put you through to the "
                "office. One moment please.",
            )
        # Both unclear: ask for both, since each attempt counts towards its transfer.
        both = f"{retry} {email_retry}" if email_retry else retry
        return f"{both}\n\n{visits.request_state(conv)}"
    if email_retry:
        return f"{email_retry}\n\n{visits.request_state(conv)}"
    return visits.offer_next(conv, req)
