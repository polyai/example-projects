from _gen import *  # <AUTO GENERATED>
from flows.cancel_booking.functions.cancel_booking import cancel_question
from functions import bookings, connector_flows


def cancel_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the booking and ask the question."""
    gate = connector_flows.gate(conv, "cancel_booking")
    if gate:
        return gate
    conv.write_metric("CANCEL_FLOW_INITIATED", write_once=True)
    flow.goto_step("Cancel Booking", "caller verified")
    picked = bookings.select_for_task(conv, "cancel")
    booking = bookings.selected(conv)
    if not booking:
        return picked
    found = bookings.found_from(conv)
    return f"{picked}\n\n{found}{cancel_question(conv, booking)}".strip()
