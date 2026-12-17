from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, places


@func_description(
    "The caller is looking for a place for a child, wants to know which room or fee applies, or wants to join the waitlist. Call it as soon as that's clear, even mid-sentence; then pass what they've said to check_openings. Never for a caller who sounds like a child or speaks for a parent ('my mom wants to know'): ask for a grown-up instead."
)
@func_parameter(
    "asked_for_waitlist",
    "'true' if the caller has asked to join or be put on the waitlist. Otherwise 'false'.",
)
def start_place_inquiry(conv: Conversation, asked_for_waitlist: str):
    conv.write_metric("PRIMARY_INTENT", "PLACE_INQUIRY")
    off = connector_flows.gate(conv, "place_inquiry")
    if off:
        return off
    req = places.request(conv)
    if str(asked_for_waitlist or "").strip().lower() == "true":
        req["wants_waitlist"] = True
    places.save(conv, req)
    conv.goto_flow("place_inquiry")
    if req["ref"]:
        return (
            f"This family is already on the waitlist ({req['ref']}). Ask if there's anything "
            "else, or offer a tour (call start_tour)."
        )
    gap = places.missing(conv, req)
    return (
        "If the caller has already said the birth or due date, the start month, full or part "
        "time, or a room, call check_openings with them now. Otherwise "
        + (f"ask for {gap}." if gap else "carry on.")
        + f"\n\n{places.state(conv)}"
    )
