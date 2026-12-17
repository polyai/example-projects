from _gen import *  # <AUTO GENERATED>
from functions import billing, moves


def moving_entry(conv: Conversation, flow: Flow):
    """Entry gate: unverified callers go to verify_caller and come back here."""
    gate = billing.gate(conv, "moving_home")
    if gate:
        return gate

    conv.write_metric("MOVE_FLOW_INITIATED", write_once=True)
    flow.goto_step("Moving Home", "caller verified")
    if billing.take_entry_said(conv):
        # The tool that brought the caller here has already said what comes next.
        return "Follow the previous tool response."
    return moves.entry_instruction(conv)
