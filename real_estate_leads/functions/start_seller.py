from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, leads


@func_description(
    "The caller is selling a home, or asks what their home is worth. Call it as soon as that's clear; then pass anything they've said to update_seller."
)
def start_seller(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "SELLER")
    gate = connector_flows.gate(conv, "seller_valuation")
    if gate:
        return gate
    req = leads.request(conv, "seller")
    if conv.current_flow == "seller_valuation" and not leads.already_booked(req):
        return "You're already on this valuation; carry on with update_seller."
    conv.goto_flow("seller_valuation")
    if leads.already_booked(req):
        return (
            f"They already have a valuation visit booked for {leads.say_slot(conv, req['booked'])}. "
            "If they want a different day or time, call find_valuation_slot with it now; the new "
            f"booking replaces the old one.\n\n{leads.request_state(conv, 'seller')}"
        )
    req = leads.new_seller()
    confirm.forget_readback(conv, "seller")
    leads.take_phone(conv, req, "")
    leads.save(conv, req)
    told = (
        "If they asked what it's worth or for a price, say we can't value a home by phone; one of "
        f"our agents can at {leads.words(conv, 'valuation')}. "
    )
    return (
        f"{told}Never give a value, a range, pricing advice or a commission rate. If they've "
        "already said when they'd sell, the home's address and city, whether they're also buying, "
        "their name or number, call update_seller with it now, before you reply; a day or time, "
        "call find_valuation_slot. Otherwise ask when they'd like to sell.\n\n"
        f"{leads.request_state(conv, 'seller')}"
    )
