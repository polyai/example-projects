from _gen import *  # <AUTO GENERATED>
from functions import cleans


@func_description(
    "Save when the caller would like the clean and get the crew arrival window to offer, or the next one after the window they turned down. Call it whenever they say or change the day or time that suits (even before the other details: it saves it and says what's still needed), or say no to the window offered."
)
@func_parameter(
    "date",
    "The day they asked for as YYYY-MM-DD, worked out from the date guide ('friday', 'the 22nd'). If what they said could be more than one day, ask first. Empty if they named no day or want the soonest.",
)
@func_parameter(
    "time_of_day",
    "'morning' (the 8 to 9am window), 'afternoon' (1 to 2pm) or 'any'. Empty if not said.",
)
@func_parameter(
    "earliest",
    "'true' when the caller wants the soonest window or any day; otherwise 'false'.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the window you offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me see what we have.", 3), ("One more moment.", 3)],
)
def find_clean_window(
    conv: Conversation,
    flow: Flow,
    date: str,
    time_of_day: str,
    earliest: str,
    wants_different_time: str,
):
    req = cleans.request(conv)
    before = (req["preferred_day"], req["time_of_day"])
    error = cleans.take_when(conv, req, date, time_of_day, earliest)
    if error:
        cleans.save(conv, req)
        return f"{error}\n\n{cleans.request_state(conv)}"
    rejected = str(wants_different_time or "").strip().lower() == "true"
    changed = before != (req["preferred_day"], req["time_of_day"])
    after = req["offer"] if rejected and req["offer"] and not changed else None
    if req["booked"] and not req["offer"] and not changed and not rejected:
        cleans.save(conv, req)
        return (
            "Nothing changed: the clean is already booked for that. Ask if there's anything "
            f"else.\n\n{cleans.request_state(conv)}"
        )
    return cleans.offer_next(conv, req, new_window=True, after=after)
