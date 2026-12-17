from _gen import *  # <AUTO GENERATED>
from functions import absences, connector_flows


@func_description(
    "The caller wants to report a student absent (off sick, an appointment, away). Call it as soon as that's clear, even if they're also giving details. It checks who the caller is first."
)
def start_absence(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "REPORT_ABSENCE")
    if absences.request(conv)["ref"]:
        absences.save(conv, absences.fresh())
    gate = connector_flows.gate(conv, "report_absence")
    if gate:
        return gate
    conv.goto_flow("report_absence")
    return (
        "The caller is verified. Carry on with the absence the next instruction gives; never ask "
        "about symptoms or medical details."
    )
