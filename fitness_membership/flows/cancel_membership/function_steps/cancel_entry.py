from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, membership


def cancel_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then make the one retention offer (or ask the cancel question)."""
    gate = connector_flows.gate(conv, "cancel_membership")
    if gate:
        return gate
    conv.write_metric("CANCEL_FLOW_INITIATED", write_once=True)
    flow.goto_step("Cancel Membership", "caller verified")
    record = membership.member(conv)
    stopped = membership.not_active_line(conv, record)
    if stopped and record.get("status") == "cancelled":
        return f"{stopped} Then ask if there's anything else."
    return membership.offer_line(conv, record)
