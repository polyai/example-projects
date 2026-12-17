from _gen import *  # <AUTO GENERATED>
from functions import visits


@func_description(
    "Save when the caller would like the visit and get the arrival window to offer, or the next one after the window they turned down. Call it whenever they say or change the day or time that suits, including a later or earlier window the same day or a new time for the visit they've booked, or say no to the window offered. A time they name is where the search starts (the nearest free window at or after it), never something to refuse."
)
@func_parameter(
    "preferred_date",
    "The day the caller asked for as YYYY-MM-DD, worked out from the date guide. Empty if they named no day or want the soonest.",
)
@func_parameter(
    "time_of_day",
    "When in the day suits: 'morning', 'afternoon', 'evening' or 'any'. Empty if not said.",
)
@func_parameter(
    "earliest",
    "'true' when the caller wants the soonest window, whatever the day. Otherwise 'false'.",
)
@func_parameter(
    "start_from",
    "The earliest the window may start, as HH:MM (24-hour), when the caller names a clock time: 'around 10' or 'from 10' = '10:00', 'after lunch' = '13:00'. 'later' (the word) when they want a later window than the one offered or booked but name no clock time ('a bit later', 'later that morning'): never work that time out from the window yourself. 'earlier' (the word) the same way when they want an earlier window ('anything earlier?', 'can you come sooner that day?'). Empty if they named no time.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the window you offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("Let me see what we have.", 3),
        ("One more moment.", 3),
        ("Still checking.", 3),
    ],
)
def find_visit_window(
    conv: Conversation,
    flow: Flow,
    preferred_date: str,
    time_of_day: str,
    earliest: str,
    start_from: str,
    wants_different_time: str,
):
    req = visits.request(conv)
    earlier_than = None
    if str(start_from or "").strip().lower() == "earlier":
        earlier_than = req["offer"] or req["booked"]
        if not earlier_than:
            return (
                "There's no window yet to be earlier than. Ask what day and time suit, then call "
                f"again.\n\n{visits.request_state(conv)}"
            )
        start_from = ""
        if not str(preferred_date or "").strip():
            preferred_date = earlier_than["date"]
    before = (req["preferred_day"], req["time_of_day"], req["from_hour"])
    error = visits.take_when(
        conv, req, preferred_date, time_of_day, earliest, start_from
    )
    if error:
        return f"{error}\n\n{visits.request_state(conv)}"
    rejected = str(wants_different_time or "").strip().lower() == "true"
    changed = before != (req["preferred_day"], req["time_of_day"], req["from_hour"])
    after = req["offer"] if rejected and req["offer"] and not changed else None
    if (
        req["booked"]
        and not req["offer"]
        and not changed
        and not rejected
        and not earlier_than
    ):
        visits.save(conv, req)
        return (
            "Nothing changed: the visit is already booked for that. Ask if there's anything "
            f"else.\n\n{visits.request_state(conv)}"
        )
    if earlier_than:
        req["from_hour"] = None
        return visits.offer_next(conv, req, new_window=True, before=earlier_than)
    return visits.offer_next(conv, req, new_window=True, after=after)
