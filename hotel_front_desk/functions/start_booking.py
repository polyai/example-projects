from _gen import *  # <AUTO GENERATED>
from flows.book_stay.functions.check_availability import stay_state
from functions import connector_flows


@func_description(
    "The caller wants a price for a stay or to book a room. Call it as soon as that's clear, even if they're also giving details."
)
def start_booking(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "BOOK_STAY")
    gate = connector_flows.gate(conv, "book_stay", verify=False)
    if gate:
        return gate
    if conv.current_flow == "book_stay" and not conv.state.link_sent:
        return "You're already on this; carry on with check_availability and send_booking_link."
    conv.state.stay = None
    conv.state.booking_contact = None
    conv.state.link_sent = False
    conv.goto_flow("book_stay")
    return (
        "Help the caller with a quote and a booking link. If they've already said the check-in "
        "day, nights, guests or a room type, call check_availability with that now; if they gave "
        "their name or a number to text, call send_booking_link with those too. Otherwise ask "
        "which day they'd like to check in.\n\n" + stay_state(conv)
    )
