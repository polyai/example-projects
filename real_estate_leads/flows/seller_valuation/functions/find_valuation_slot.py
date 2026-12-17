from _gen import *  # <AUTO GENERATED>
from functions import leads


@func_description(
    "Save the day and time that suit the seller for the valuation visit, and get the slot to offer, or the next one after the slot they turned down. Call it whenever they say or change the day or time, or say no to the slot offered."
)
@func_parameter(
    "preferred_day",
    "The day they asked for as YYYY-MM-DD, worked out from the date guide ('Friday' is the next Friday in the guide). If what they said could be more than one day, ask first. Empty if unchanged or not said.",
)
@func_parameter(
    "earliest", "'true' if they want the soonest slot, any day. Otherwise 'false'."
)
@func_parameter(
    "time_of_day",
    "One of: morning, afternoon, evening, any. Empty if unchanged or not said.",
)
@func_parameter(
    "exact_time",
    "A specific time they asked for, as 24-hour HH:MM (2pm is '14:00'). If they didn't say am or pm and it isn't clear, ask. Empty if none.",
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
def find_valuation_slot(
    conv: Conversation,
    flow: Flow,
    preferred_day: str,
    earliest: str,
    time_of_day: str,
    exact_time: str,
    wants_different_time: str,
):
    req = leads.request(conv, "seller")
    before = (req["preferred_day"], req["preferred_time"])
    error = leads.take_when(conv, req, preferred_day, earliest, time_of_day, exact_time)
    if error:
        return f"{error}\n\n{leads.request_state(conv, 'seller')}"
    rejected = str(wants_different_time or "").strip().lower() == "true"
    changed = before != (req["preferred_day"], req["preferred_time"])
    after = req["offer"] if rejected and req["offer"] and not changed else None
    if leads.already_booked(req) and not changed and not rejected:
        leads.save(conv, req)
        return (
            "Nothing changed: the valuation visit is already booked for that. Ask if there's "
            f"anything else.\n\n{leads.request_state(conv, 'seller')}"
        )
    return leads.offer_next(conv, req, new_slot=changed or rejected, after=after)
