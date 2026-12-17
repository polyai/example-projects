from _gen import *  # <AUTO GENERATED>
from flows.book_service.functions.find_service_time import request_state
from functions import connector_flows


@func_description(
    "The caller wants to book a service or repair (oil change, tires, brakes, battery, recall check, alignment, a warning light or noise, maintenance). Call it as soon as that's clear, even if they're also giving details. A do-not-drive sign goes to start_tow_in instead."
)
def start_booking(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "BOOK_SERVICE")
    off = connector_flows.gate(conv, "book_service")
    if off is not None:
        return off
    if conv.state.do_not_drive_sign:
        return (
            "This car has a do-not-drive sign, so it comes in only as a tow-in: call start_tow_in "
            "now. Never offer a drop-off or a time."
        )
    if conv.current_flow == "book_service" and not conv.state.booked_text:
        return "You're already booking this service; carry on with find_service_time and update_booking_details."
    conv.state.booking = None
    conv.state.booked_id = ""
    conv.state.booked_text = ""
    conv.goto_flow("book_service")
    return (
        "Help the caller book a service. If they've already said what the car needs, wait or "
        "drop-off, or a day or time, call find_service_time with that now. If they gave the car, "
        "what's wrong, their name, a phone number or a ride, call update_booking_details with "
        "those too. For a check-engine light, ask whether it's steady or flashing first. "
        "Otherwise ask what the car needs.\n\n" + request_state(conv)
    )
