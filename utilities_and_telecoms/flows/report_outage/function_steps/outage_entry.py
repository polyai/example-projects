from _gen import *  # <AUTO GENERATED>
from functions import billing, connector_flows, outages


def outage_entry(conv: Conversation, flow: Flow):
    """Entry: the flow's switch, then the Report Outage step. No ID&V."""
    off = connector_flows.switched_off(conv, "report_outage")
    if off:
        return off
    flow.goto_step("Report Outage", "outage reported")
    if billing.take_entry_said(conv):
        return "Follow the previous tool response."
    return outages.entry_instruction(conv)
