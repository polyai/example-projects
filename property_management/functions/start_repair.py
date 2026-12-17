from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, repairs


@func_description(
    "The caller wants to report something that needs fixing and it isn't one of the emergencies in your instructions (a leak, a broken appliance, no heat, a garage door, pests, keys and so on). Call it as soon as that's clear, even if they're also giving details; then pass the details to the repair tools."
)
def start_repair(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "REPORT_REPAIR")
    gate = connector_flows.gate(conv, "report_repair")
    if gate:
        return gate
    req = repairs.request(conv)
    if conv.current_flow == "report_repair" and not req["ticket"]:
        return "You're already taking this repair; carry on with the repair tools."
    if req["ticket"]:
        # A second repair on the same call keeps who and where, and starts a new problem.
        keep = {k: req[k] for k in ("building", "unit", "location_ok", "name", "phone")}
        keep["phone_from_caller_id"] = req["phone_from_caller_id"]
        req = {**repairs.new_request(), **keep}
    else:
        req = repairs.new_request()
    repairs.save(conv, req)
    conv.goto_flow("report_repair")
    return (
        "Take the repair request. If they've already said what's wrong, call update_repair "
        "with it now; if they've given the building and apartment, call update_location; if "
        "they've given their name, number, entry or pets, call update_contact. Do all of that "
        "before you reply. Otherwise ask the first follow-up question from the matching topic."
        f"\n\n{repairs.request_state(conv)}"
    )
