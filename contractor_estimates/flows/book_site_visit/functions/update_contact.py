from _gen import *  # <AUTO GENERATED>
from functions import dates, visits
from functions.handoff import transfer


@func_description(
    "Save who the site visit is for: the caller's name, the home's street address and the best number to reach them. Call it whenever the caller gives or corrects any of these. It says what to ask next, and offers a slot once it can. A day or time for the visit goes to find_visit_slot."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "street_address",
    "The street address of the home, as they said it. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '6145550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
def update_contact(
    conv: Conversation, flow: Flow, name: str, street_address: str, phone_number: str
):
    req = visits.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "This visit is already booked. To change the name, address or number on it, take a "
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
    retry = visits.take_phone(conv, req, phone_number)
    visits.save(conv, req)
    if retry:
        if req["phone_unclear"] >= visits.MAX_UNCLEAR_PHONE:
            return transfer(
                conv,
                "BOOKING_PHONE_NOT_CAPTURED",
                "Sorry, I'm having trouble getting your number. Let me put you through to the "
                "office. One moment please.",
            )
        return f"{retry}\n\n{visits.request_state(conv)}"
    return visits.offer_next(conv, req)
