from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, outages


@func_description(
    "Immediately enter an outage or fault report (no power, gas, water, broadband or signal), retaining details; not for danger."
)
def start_report_outage(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "REPORT_OUTAGE")
    off = connector_flows.gate(conv, "report_outage")
    if off:
        return off
    line = outages.entry_instruction(conv)
    conv.state.entry_said = True  # the flow's entry step says nothing more
    conv.goto_flow("report_outage")
    return line
