from _gen import *  # <AUTO GENERATED>
from functions import visits


@func_description(
    "Save when the caller would like the site visit and get the slot to offer, or the next one after the slot they turned down. Call it whenever they say or change the day or time that suits, or say no to the slot offered."
)
@func_parameter(
    "preferred_day",
    "The day they asked for as YYYY-MM-DD, worked out from the date guide ('Saturday' is the next Saturday in the guide). If what they said could be more than one day, ask first. Empty if unchanged or not said.",
)
@func_parameter(
    "earliest",
    "'true' if they're flexible or want the soonest visit. Otherwise 'false'.",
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
def find_visit_slot(
    conv: Conversation,
    flow: Flow,
    preferred_day: str,
    earliest: str,
    time_of_day: str,
    wants_different_time: str,
):
    req = visits.request(conv)
    before = (req["preferred_day"], req["time_of_day"])
    error = visits.take_when(conv, req, preferred_day, earliest, time_of_day)
    if error:
        return f"{error}\n\n{visits.request_state(conv)}"
    rejected = str(wants_different_time or "").strip().lower() == "true"
    changed = before != (req["preferred_day"], req["time_of_day"])
    after = req["offer"] if rejected and req["offer"] and not changed else None
    if req["booked"] and not req["offer"] and not changed and not rejected:
        visits.save(conv, req)
        return (
            "Nothing changed: the visit is already booked for that. Ask if there's anything "
            f"else.\n\n{visits.request_state(conv)}"
        )
    return visits.offer_next(conv, req, new_window=True, after=after)
