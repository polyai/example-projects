from _gen import *  # <AUTO GENERATED>
from functions import absences, connector_flows


def absence_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify (lax), then ask for the days and the reason."""
    gate = connector_flows.gate(conv, "report_absence")
    if gate:
        return gate
    conv.write_metric("ABSENCE_FLOW_INITIATED", write_once=True)
    flow.goto_step("Report Absence", "caller verified")
    return absences.next_line(conv)
