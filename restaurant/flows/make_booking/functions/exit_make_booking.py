from _gen import *  # <AUTO GENERATED>
from functions.cross_sell_utils import leave_booking
from functions.write_confirmation_utils import withdraw_pending


@func_description("Exit when caller abandons booking.")
def exit_make_booking(conv: Conversation, flow: Flow):
    # A read-back left unanswered here must be asked again if the task comes back.
    withdraw_pending(conv)
    conv.state.held_slot_dropped = True
    # The caller rang the original site; don't leave the call on a sister site.
    leave_booking(conv)
    conv.write_metric("ESCAPED_PRIMARY_INTENT")
    conv.exit_flow()
    return "Continue the conversation naturally. Ask if there's anything else you can help with."
