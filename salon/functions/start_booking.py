from _gen import *  # <AUTO GENERATED>
from flows.book_appointment.functions.find_appointment_time import request_state
from functions import connector_flows


@func_description(
    "The caller wants to book a service (a cut, blowout, color, highlights, balayage, brows or a color consultation). Call it as soon as that's clear, even if they're also giving details."
)
def start_booking(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "BOOK_APPOINTMENT")
    gate = connector_flows.gate(conv, "book_appointment", verify=False)
    if gate:
        return gate
    if conv.current_flow == "book_appointment" and not conv.state.booked_booking_id:
        return (
            "You're already booking this; carry on with find_appointment_time and "
            "update_client_details."
        )
    conv.state.booking = None
    conv.state.booked_booking_id = ""
    conv.goto_flow("book_appointment")
    return (
        "Help the caller book. If they've already said the service, a stylist, whether they've "
        "had color with us before, or a day or time, call find_appointment_time with that now. If "
        "they gave their name or a phone number, call update_client_details with those too. "
        "Otherwise ask which service they'd like.\n\n" + request_state(conv)
    )
