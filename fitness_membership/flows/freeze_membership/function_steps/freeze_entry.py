from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, membership


def freeze_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then check the freeze rules and ask the question."""
    gate = connector_flows.gate(conv, "freeze_membership")
    if gate:
        return gate
    conv.write_metric("FREEZE_FLOW_INITIATED", write_once=True)
    flow.goto_step("Freeze Membership", "caller verified")
    record = membership.member(conv)
    stopped = membership.not_active_line(conv, record)
    if stopped:
        return f"{stopped} Then ask if there's anything else."
    months = membership.freeze_request(conv)["months"]
    problem = membership.freeze_problem(conv, record, months)
    if problem:
        return (
            problem
            + "\n\n"
            + membership.freeze_state(conv, months, "Wait for their answer.")
        )
    return membership.ask_freeze(conv, record, months)
