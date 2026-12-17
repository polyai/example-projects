from _gen import *  # <AUTO GENERATED>
from functions.cross_sell_utils import _switch_back_to_original
from functions.write_confirmation_utils import withdraw_pending


@func_description("Exit when caller abandons booking.")
def exit_make_booking(conv: Conversation, flow: Flow):
    # A read-back left unanswered here must be asked again if the task comes back.
    withdraw_pending(conv)
    # The caller rang the original site; don't leave the call on a sister site.
    _switch_back_to_original(conv)
    conv.write_metric("ESCAPED_PRIMARY_INTENT")
    conv.exit_flow()
    return "Continue the conversation naturally. Ask if there's anything else you can help with."
