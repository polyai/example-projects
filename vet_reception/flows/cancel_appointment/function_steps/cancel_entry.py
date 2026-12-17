from _gen import *  # <AUTO GENERATED>
from flows.cancel_appointment.functions.cancel_appointment import cancel_question
from functions import appointments, connector_flows


def cancel_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the appointment and ask the question."""
    gate = connector_flows.gate(conv, "cancel_appointment")
    if gate:
        return gate
    conv.write_metric("CANCEL_FLOW_INITIATED", write_once=True)
    flow.goto_step("Cancel Appointment", "caller verified")
    picked = appointments.select_for_task(conv, "cancel")
    appointment = appointments.selected(conv)
    if not appointment:
        return picked
    found = appointments.found_from(conv)
    return f"{picked}\n\n{found}{cancel_question(conv, appointment)}".strip()
