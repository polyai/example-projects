from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, consultations
from functions.changes import reschedule_intro


def reschedule_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the consultation to move."""
    gate = connector_flows.gate(conv, "reschedule_consultation")
    if gate:
        return gate
    conv.write_metric("RESCHEDULE_FLOW_INITIATED", write_once=True)
    flow.goto_step("Reschedule Consultation", "caller verified")
    picked = consultations.select_for_task(conv, "reschedule")
    booking = consultations.selected(conv)
    if not booking:
        return picked
    return f"{picked}\n\n{reschedule_intro(conv, booking)}".strip()
