from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.booking import request_state


@func_description(
    "The caller wants to book a consultation (injectables, laser or a skin treatment). Call it as soon as that's clear, even if they're also giving details."
)
def start_booking(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "BOOK_CONSULTATION")
    gate = connector_flows.gate(conv, "book_consultation", verify=False)
    if gate:
        return gate
    if conv.current_flow == "book_consultation" and not conv.state.booked_id:
        return (
            "You're already booking this consultation; carry on with find_consultation_time and "
            "update_client_details."
        )
    conv.state.booking = None
    conv.state.booked_id = ""
    conv.goto_flow("book_consultation")
    return (
        "Help the caller book a consultation. If they've already said what they'd like to "
        "address, or a day or time, call find_consultation_time with that now. If they gave "
        "their name, a mobile number or their age, call update_client_details with those too. "
        "Otherwise ask what they'd like to address.\n\n" + request_state(conv)
    )
