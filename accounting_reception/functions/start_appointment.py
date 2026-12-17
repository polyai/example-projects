from _gen import *  # <AUTO GENERATED>
from functions import appointments, confirm, connector_flows


@func_description(
    "The caller asks to book a meeting: a tax return meeting, a business consult or a review of an IRS or state letter. Call it as soon as that's clear, with everything they've said. If they also said how they'd like to meet, pass it to update_appointment after this. Not for a caller who wants someone to know something or to leave a message: start_message."
)
@func_parameter(
    "service",
    "tax_return_meeting (an individual's return or extension), business_consult (a business, bookkeeping or payroll) or notice_review (a letter from the IRS or the state). Empty if not clear yet.",
)
@func_parameter(
    "client_status",
    "'new' or 'existing' only if the caller said whether they've worked with us before. Never guess; empty if not said, and the tool asks.",
)
@func_parameter(
    "date",
    "The day they asked for as YYYY-MM-DD (use the date guide). Empty if they didn't name a day or want the soonest.",
)
@func_parameter(
    "time_of_day",
    "'morning', 'afternoon', 'evening' or 'any' if they said what time of day suits. Empty if not said.",
)
@func_parameter(
    "caller_name", "The caller's full name if they've said it. Empty if not."
)
@func_parameter(
    "phone_number",
    "A number to reach them that the caller said, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Empty if none, or if they want the number they're calling from. Only the number, no words around it; start with + if the caller gives a country code.",
)
def start_appointment(
    conv: Conversation,
    service: str,
    client_status: str,
    date: str,
    time_of_day: str,
    caller_name: str,
    phone_number: str,
):
    conv.write_metric("PRIMARY_INTENT", "BOOK_APPOINTMENT")
    off = connector_flows.gate(conv, "book_appointment")
    if off:
        return off
    for name, value, allowed in (
        ("service", service, appointments.SERVICES),
        ("client_status", client_status, appointments.STATUSES),
    ):
        if appointments.one_of(value, allowed) is None:
            return appointments.must_be(name, allowed)
    req = appointments.request(conv)
    if conv.current_flow == "book_appointment" and not req["booked"]:
        new = appointments.norm_service(service)
        if new and new != req["service"]:
            req["service"] = new
            if req["format"] not in appointments.SERVICES[new]["formats"]:
                req["format"] = ""
            req["offered"], req["chosen"] = [], None
            confirm.forget_readback(conv, appointments.KEY)
            return appointments.next_step(conv, req)
        appointments.save(conv, req)
        return "You're already booking this meeting; carry on with the flow's tools."
    if req["booked"]:
        conv.goto_flow("book_appointment")
        return (
            f"They already have a {appointments.label(req)} booked for "
            f"{appointments.say_slot(conv, req['booked'])}. If they want a different day or time, "
            "call find_appointment_slots with it; the new booking replaces the old one."
            f"\n\n{appointments.state(conv, req)}"
        )
    req = appointments.new_request()
    confirm.forget_readback(conv, appointments.KEY)
    error = appointments.take_when(conv, req, date, time_of_day)
    if error:
        return error
    req["service"] = appointments.norm_service(service) or ""
    req["client_status"] = appointments.norm_status(client_status) or ""
    appointments.take_name(req, caller_name)
    retry = appointments.take_phone(conv, req, phone_number, "update_appointment")
    conv.goto_flow("book_appointment")
    return appointments.next_step(conv, req, retry)
