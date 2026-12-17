from _gen import *  # <AUTO GENERATED>
from flows.book_appointment.functions.find_appointment_time import request_state
from functions import connector_flows


@func_description(
    "The caller wants to book a visit for a dog or cat (a checkup, vaccines, or a sick visit). Call it as soon as that's clear, even if they're also giving details."
)
def start_booking(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "BOOK_APPOINTMENT")
    gate = connector_flows.gate(conv, "book_appointment", verify=False)
    if gate:
        return gate
    if conv.current_flow == "book_appointment" and not conv.state.booked_appointment_id:
        return "You're already booking this visit; carry on with find_appointment_time and update_pet_details."
    conv.state.booking = None
    conv.state.booked_appointment_id = ""
    conv.goto_flow("book_appointment")
    return (
        "Help the caller book a visit. If they've already said what it's for or a day or time, "
        "call find_appointment_time with that now. If they gave the pet's name, whether it's a "
        "dog or a cat, what's wrong, the owner's name or a phone number, call update_pet_details "
        "with those too. Otherwise ask what the visit is for.\n\n" + request_state(conv)
    )
