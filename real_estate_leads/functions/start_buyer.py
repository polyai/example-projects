from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, leads


@func_description(
    "The caller is buying: asking about a home they saw, searching for one, or wanting a showing or a call with a buyer's agent. Call it as soon as that's clear, with any home or search they've named; it looks the home up and says what to ask next."
)
@func_parameter(
    "appointment_type",
    "'showing' if they asked to see or tour a home, 'buyer_call' if they asked to talk to a buyer's agent, empty if they're only asking about a home or searching.",
)
@func_parameter(
    "home",
    "The address or listing number of a home they named, as said. Empty if none.",
)
@func_parameter(
    "area", "The city or area they want to search, as said. Empty if not said."
)
@func_parameter(
    "max_price",
    "Their top price in dollars, as digits, e.g. '650000'. Empty if not said.",
)
@func_parameter(
    "min_bedrooms", "The fewest bedrooms they want, as digits. Empty if not said."
)
def start_buyer(
    conv: Conversation,
    appointment_type: str,
    home: str,
    area: str,
    max_price: str,
    min_bedrooms: str,
):
    conv.write_metric("PRIMARY_INTENT", "BUYER")
    gate = connector_flows.gate(conv, "buyer_appointment")
    if gate:
        return gate
    wanted = str(appointment_type or "").strip().lower()
    if wanted and wanted not in ("showing", "buyer_call"):
        return "appointment_type must be showing or buyer_call (or empty). Call again with one."
    req = leads.request(conv, "buyer")
    if conv.current_flow == "buyer_appointment" and not leads.already_booked(req):
        if wanted:
            req["wants_visit"] = True
            if wanted == "buyer_call" or not req["kind"]:
                req["kind"] = wanted
        first_line = leads.lookup(conv, req, home, area, max_price, min_bedrooms)
        return leads.offer_next(conv, req, new_slot=True, lead=first_line)
    conv.goto_flow("buyer_appointment")
    if leads.already_booked(req):
        return (
            f"They already have {leads.words(conv, req['booked']['kind'])} booked for "
            f"{leads.say_slot(conv, req['booked'])}. If they want a different day or time, call "
            "find_buyer_slot with it now; the new booking replaces the old one. For another "
            f"home, call find_home with it.\n\n{leads.request_state(conv, 'buyer')}"
        )
    req = leads.new_buyer(wanted)
    confirm.forget_readback(conv, "buyer")
    leads.take_phone(conv, req, "")
    first_line = leads.lookup(conv, req, home, area, max_price, min_bedrooms)
    leads.save(conv, req)
    if not first_line:
        return (
            "Help the caller find a home and book a showing or a call with a buyer's agent. If "
            "they've already said whether they work with another agent, their financing, when "
            "they'd move, their name or number, call update_buyer with it now; a day or time, "
            "call find_buyer_slot. Otherwise ask which home they'd like to see, or the area, "
            "price range and bedrooms for a search. Never give an opinion on value.\n\n"
            f"{leads.request_state(conv, 'buyer')}"
        )
    return (
        "If they've already said whether they work with another agent, their financing, when "
        "they'd move, their name or number, call update_buyer with it now, before you reply.\n"
        + leads.offer_next(conv, req, lead=first_line)
    )
