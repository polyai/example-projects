from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, consultations
from functions.changes import cancel_question


def cancel_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the consultation and ask the question."""
    gate = connector_flows.gate(conv, "cancel_consultation")
    if gate:
        return gate
    conv.write_metric("CANCEL_FLOW_INITIATED", write_once=True)
    flow.goto_step("Cancel Consultation", "caller verified")
    picked = consultations.select_for_task(conv, "cancel")
    booking = consultations.selected(conv)
    if not booking:
        return picked
    found = consultations.found_from(conv)
    return f"{picked}\n\n{found}{cancel_question(conv, booking)}".strip()
