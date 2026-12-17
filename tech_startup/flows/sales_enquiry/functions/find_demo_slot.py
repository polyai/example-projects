from _gen import *  # <AUTO GENERATED>
from functions import leads


@func_description(
    "Save when the caller would like the demo and get the slot to offer, or the next one after the slot they turned down. Call it whenever they say or change the day or time that suits, or say no to the slot offered."
)
@func_parameter(
    "preferred_day",
    "The day they asked for as YYYY-MM-DD, worked out from the date guide. Empty for the soonest, or if unchanged.",
)
@func_parameter(
    "time_of_day", "One of: morning, afternoon, any. Empty if unchanged or not said."
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the slot you offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me see what we have.", 3), ("One more moment.", 3)],
)
def find_demo_slot(
    conv: Conversation,
    flow: Flow,
    preferred_day: str,
    time_of_day: str,
    wants_different_time: str,
):
    current = leads.lead(conv)
    if current["saved"]:
        return "This enquiry is already saved; don't save it again. Ask if there's anything else."
    # Asking for a slot is asking for a demo.
    if current["wants_demo"] is not True:
        current["wants_demo"], current["offer"] = True, None
    if leads.missing(current):
        return leads.ask(conv, current)
    before = (current["preferred_day"], current["time_of_day"])
    error = leads.take_when(conv, current, preferred_day, time_of_day)
    if error:
        return f"{error}\n\n{leads.lead_state(conv)}"
    rejected = str(wants_different_time or "").strip().lower() == "true"
    changed = before != (current["preferred_day"], current["time_of_day"])
    after = current["offer"] if rejected and current["offer"] and not changed else None
    offer, note = leads.find_slot(conv, current, after)
    if offer is None:
        current["offer"], current["wants_demo"] = None, False
        leads.save(conv, current)
        return (
            "There are no open demo slots in the next two weeks. Say so, and offer to pass their "
            "details to the sales team instead (then call update_lead with wants_demo 'no')."
            f"\n\n{leads.lead_state(conv)}"
        )
    current["offer"] = offer
    return leads.ask(conv, current, note)
