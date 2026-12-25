from _gen import *  # <AUTO GENERATED>
from functions.cross_sell_utils import leave_booking
from functions.write_confirmation_utils import withdraw_pending


@func_description(
    "Call if the user no longer wants to confirm, cancel, or modify a booking and abandons this task."
)
def exit_confirm_cancel_modify_booking(conv: Conversation, flow: Flow):
    # A read-back left unanswered here must be asked again if the task comes back.
    withdraw_pending(conv)
    leave_booking(conv)
    conv.state.pop("cca_intent", None)
    conv.write_metric("ESCAPED_PRIMARY_INTENT")
    conv.exit_flow()
    return "Continue the conversation naturally. Ask if there's anything else you can help with."
