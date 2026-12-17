from _gen import *  # <AUTO GENERATED>
from functions import cleans, connector_flows


@func_description(
    "The caller wants a price for a clean, or to book one (standard, deep, move-out, a plan, or a walk-through). Call it as soon as that's clear, even if they're also giving details; then pass the details to the quote and booking tools."
)
def start_quote(conv: Conversation):
    off = connector_flows.gate(conv, "quote_and_book")
    if off:
        return off
    conv.write_metric("PRIMARY_INTENT", "QUOTE_AND_BOOK")
    req = cleans.request(conv)
    if conv.current_flow == "quote_and_book" and not req["booked"]:
        return (
            "You're already on this clean; carry on with the quote and booking tools."
        )
    conv.goto_flow("quote_and_book")
    if req["booked"]:
        req["offer"] = None
        cleans.save(conv, req)
        when = cleans.say_window(conv, req["booked"])
        return (
            f"They already have {cleans.clean_words(req)} booked for {when}. If they want a "
            "different day or time, call find_clean_window with it now; the new booking replaces "
            f"the old one.\n\n{cleans.request_state(conv)}"
        )
    req = cleans.new_request()
    cleans.save(conv, req)
    return (
        "Help the caller with a price and, if they want, a booking. If they've already said the "
        "kind of clean, bedrooms, bathrooms, one time or a plan, or whether a move-out home will "
        "be empty, call update_home with it now; the ZIP code, when suits, add-ons, pets or access, "
        "call update_visit; their name, street address or number, call update_contact. Do all of "
        "that before you reply. Otherwise ask how many bedrooms and bathrooms the home has. "
        f"Prices come only from the tools.\n\n{cleans.request_state(conv)}"
    )
