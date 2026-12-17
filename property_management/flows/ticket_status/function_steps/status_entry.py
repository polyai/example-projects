from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


def status_entry(conv: Conversation, flow: Flow):
    """Entry gate: the switch, then verify, then read the tenant's work orders."""
    gate = connector_flows.gate(conv, "ticket_status")
    if gate:
        return gate
    conv.write_metric("TICKET_STATUS_FLOW_INITIATED", write_once=True)
    flow.goto_step("Ticket Status", "caller verified")
    return (
        "The caller is verified. Call check_ticket_status now, before you reply, with the ticket "
        "number or the problem they mentioned, or empty if neither."
    )
