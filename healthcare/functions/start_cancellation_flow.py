from _gen import *  # <AUTO GENERATED>
from functions import appointments


@func_description("The caller wants to cancel an existing appointment.")
def start_cancellation_flow(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "CANCEL_APPOINTMENT")
    # A read-back left unanswered on an earlier visit to a task needs asking again.
    appointments.invalidate_proposal(conv)
    appointments.forget_readback(conv, "cancel")
    # The gate transfers first when real-time config switches cancellations off.
    gate = appointments.gate(conv, "cancel_appointment")
    if gate:
        return gate
    conv.goto_flow("cancel_appointment")
    return "CANCEL: the caller is verified. Carry on with the cancellation."
