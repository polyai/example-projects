from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "Move an existing visit, including an intent switch during new booking. A caller who wants their booked visit sooner (even because the problem got worse) is moving it: use this."
)
def start_reschedule_appointment(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "MODIFY_APPOINTMENT")
    conv.state.move_request = None
    gate = connector_flows.gate(conv, "reschedule_appointment")
    if gate:
        return gate
    conv.goto_flow("reschedule_appointment")
