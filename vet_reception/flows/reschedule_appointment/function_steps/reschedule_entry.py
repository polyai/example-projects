from _gen import *  # <AUTO GENERATED>
from flows.reschedule_appointment.functions.find_new_time import reschedule_intro
from functions import appointments, connector_flows


def reschedule_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then pick the appointment to move."""
    gate = connector_flows.gate(conv, "reschedule_appointment")
    if gate:
        return gate
    conv.write_metric("RESCHEDULE_FLOW_INITIATED", write_once=True)
    flow.goto_step("Reschedule Appointment", "caller verified")
    picked = appointments.select_for_task(conv, "reschedule")
    appointment = appointments.selected(conv)
    if not appointment:
        return picked
    return f"{picked}\n\n{reschedule_intro(conv, appointment)}".strip()
