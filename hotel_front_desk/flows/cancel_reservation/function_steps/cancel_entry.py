from _gen import *  # <AUTO GENERATED>
from flows.cancel_reservation.functions.cancel_reservation import cancel_question
from functions import connector_flows, stays


def cancel_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the reservation and ask the confirmation question (or, past
    the free deadline, say the charge and offer the manager)."""
    gate = connector_flows.gate(conv, "cancel_reservation")
    if gate:
        return gate
    conv.write_metric("CANCEL_FLOW_INITIATED", write_once=True)
    flow.goto_step("Cancel Reservation", "caller verified")
    picked = stays.select_for_task(conv, "cancel")
    reservation = stays.selected(conv)
    if not reservation:
        return picked
    found = stays.found_from(conv)
    return f"{picked}\n\n{found}{cancel_question(conv, reservation)}".strip()
