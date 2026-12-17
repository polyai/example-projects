from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, stays
from functions.choose_reservation import reservation_details


def check_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the reservation and give its details."""
    gate = connector_flows.gate(conv, "check_reservation")
    if gate:
        return gate
    conv.write_metric("CHECK_FLOW_INITIATED", write_once=True)
    flow.goto_step("Check Reservation", "caller verified")
    picked = stays.select_for_task(conv, "check")
    reservation = stays.selected(conv)
    if not reservation:
        return picked
    found = stays.found_from(conv)
    return f"{picked}\n\n{found}{reservation_details(conv, reservation)}".strip()
