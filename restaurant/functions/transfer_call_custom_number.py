from _gen import *  # <AUTO GENERATED>
from functions.transfer_call import _emit_transfer


def _transfer_required_custom(conv, reason, handoff_to):
    """Internal production route selected by validated domain code."""
    return _emit_transfer(conv, reason, handoff_to)


@func_description("[DO NOT CALL] Use transfer_call to transfer the caller.")
@func_parameter("reason", "Handoff reason")
@func_parameter("handoff_to", "Destination")
def transfer_call_custom_number(conv: Conversation, reason: str, handoff_to: str):
    return "Don't call this. To transfer the caller, use transfer_call."
