from _gen import *  # <AUTO GENERATED>
from functions import leads, policy
from functions.handoff import required_handoff


@func_description(
    "Save what the seller tells you: when they'd sell, the home's street address and city, whether they're also buying, their name, and the best number to reach them. Call it whenever the caller gives or corrects any of these. It says what to ask next, and offers a valuation slot once it can."
)
@func_parameter(
    "timeline",
    "When they'd sell: 'within_3_months', '3_to_6_months', 'over_6_months' or 'not_sure'. Empty if not said.",
)
@func_parameter(
    "street_address",
    "The street address of the home they're selling, with any unit, as said. Empty if not given.",
)
@func_parameter("city", "The city the home is in, as said. Empty if not given.")
@func_parameter(
    "also_buying",
    "'true' if they're also buying a home, 'false' if not. Empty if not asked yet.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '7205550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
def update_seller(
    conv: Conversation,
    flow: Flow,
    timeline: str,
    street_address: str,
    city: str,
    also_buying: str,
    name: str,
    phone_number: str,
):
    bad = leads.bad_values(
        timeline=(timeline, leads.TIMELINES),
        also_buying=(also_buying, ("true", "false")),
    )
    if bad:
        return bad
    req = leads.request(conv, "seller")
    when = leads.norm_timeline(timeline)
    also = leads.yes_no(also_buying)
    street = leads.clean(street_address)
    town = leads.clean(city)
    if leads.already_booked(req):
        notes = []
        if when and when != req["timeline"]:
            req["timeline"] = when
            notes.append(f"selling {when}")
        if also is not None and also != req["also_buying"]:
            req["also_buying"] = also
            notes.append("also buying" if also else "not buying")
        if notes:
            return leads.note_after_booking(conv, req, ", ".join(notes))
        return (
            "The valuation visit is already booked. To change the address, name or number on it, "
            "take a message for the office with start_message. Otherwise ask if there's anything "
            "else."
        )
    if when:
        req["timeline"] = when
    if also is not None:
        req["also_buying"] = also
    if street:
        if street != req["street"]:
            req["offer"] = None if not req["booked"] else req["offer"]
        req["street"] = street
    if street or town:
        area = (
            leads.match_area(conv, town, street)
            if policy.areas(conv)
            else leads.match_area(conv, town)
        )
        if area:
            req["city"], req["out_of_area"] = area, ""
        elif town:
            req["city"], req["out_of_area"] = "", town
    leads.take_name(req, name)
    retry = leads.take_phone(conv, req, phone_number)
    leads.save(conv, req)
    if retry:
        if req["phone_unclear"] >= leads.MAX_UNCLEAR_PHONE:
            return required_handoff(
                conv,
                "SELLER_PHONE_NOT_CAPTURED",
                "Sorry, I'm having trouble getting your number. Let me put you through to the "
                "office. One moment please.",
            )
        return f"{retry}\n\n{leads.request_state(conv, 'seller')}"
    return leads.offer_next(conv, req)
