from _gen import *  # <AUTO GENERATED>
from functions import connector_flows


@func_description(
    "The caller wants to know about a work order they already have (its status, when someone is coming). Call it as soon as that's clear, before you ask for anything: the tools ask for what they need."
)
@func_parameter(
    "ticket_number",
    "The ticket number if they gave one, as LR- and its five digits, e.g. 'LR-20417'. Empty if not given.",
)
def start_ticket_status(conv: Conversation, ticket_number: str):
    conv.write_metric("PRIMARY_INTENT", "TICKET_STATUS")
    if str(ticket_number or "").strip():
        conv.state.ticket_wanted = str(ticket_number).strip()
    gate = connector_flows.gate(conv, "ticket_status")
    if gate:
        return gate
    conv.goto_flow("ticket_status")
    return "The caller is verified. Call check_ticket_status now, before you reply."
