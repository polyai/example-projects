from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, holds


@func_description(
    "The caller is planning a new event: they want to check whether a date is free, or hold a date. Call it as soon as that's clear, even mid-sentence; then pass what they've said to update_event_request."
)
@func_parameter(
    "asked_for_hold",
    "'true' if the caller has asked to hold, reserve or book a date. Otherwise 'false'.",
)
def start_event_inquiry(conv: Conversation, asked_for_hold: str):
    gate = connector_flows.gate(conv, "event_hold")
    if gate:
        return gate
    req = holds.request(conv)
    if str(asked_for_hold or "").strip().lower() == "true":
        req["wants_hold"] = True
    holds.save(conv, req)
    conv.write_metric("PRIMARY_INTENT", "EVENT_INQUIRY")
    conv.goto_flow("event_hold")
    if req["ref"]:
        return (
            f"This caller already has hold {req['ref']}; there's one hold per caller. Offer to "
            "take a message for the events team about another date (call start_message)."
        )
    gap = holds.missing(conv, req)
    return (
        "If the caller has already said the kind of event, the date, the guest count or a budget, "
        "call update_event_request with them now. Otherwise "
        + (f"ask for {gap}." if gap else "carry on.")
        + f"\n\n{holds.state(conv)}"
    )
