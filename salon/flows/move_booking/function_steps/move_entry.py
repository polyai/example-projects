from _gen import *  # <AUTO GENERATED>
from flows.move_booking.functions.find_new_time import move_intro
from functions import bookings, connector_flows


def move_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the booking to move."""
    gate = connector_flows.gate(conv, "move_booking")
    if gate:
        return gate
    conv.write_metric("MOVE_FLOW_INITIATED", write_once=True)
    flow.goto_step("Move Booking", "caller verified")
    picked = bookings.select_for_task(conv, "move")
    booking = bookings.selected(conv)
    if not booking:
        return picked
    return f"{picked}\n\n{move_intro(conv, booking)}".strip()
