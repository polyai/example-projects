from _gen import *  # <AUTO GENERATED>
from flows.schedule_appointment.functions.update_visit_request import request_state
from functions import connector_flows


def schedule_entry(conv: Conversation, flow: Flow):
    """Entry gate: unverified callers go to verify_caller and come back here."""
    conv.state.task = "schedule"
    gate = connector_flows.gate(conv, "schedule_appointment")
    if gate:
        return gate

    conv.write_metric("MAKE_APPOINTMENT_FLOW_INITIATED", write_once=True)
    flow.goto_step("Schedule Visit", "caller verified")
    return (
        "Help the caller book a visit. If they've already said what the problem is, call "
        "update_visit_request with it now; if they've said when suits (today, a day, the earliest), "
        "call find_visit_time with it as well (today is today's date), instead "
        "of asking when. Never ask again for anything they've said, and don't ask for a name, an "
        f"address or a contact number.\n\n{request_state(conv)}"
    )
