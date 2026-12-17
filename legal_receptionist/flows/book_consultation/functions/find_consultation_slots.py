from _gen import *  # <AUTO GENERATED>
from functions import confirm, consults


@func_description(
    "Save the day or time the caller wants and get the free time to offer, or the next one after the time they turned down. Call it whenever they say or change the day or time that suits, or say no to the time offered."
)
@func_parameter(
    "date",
    "The day they asked for as YYYY-MM-DD, worked out with the date guide ('Friday', 'November 3rd', 'tomorrow'). Empty if not said or unchanged.",
)
@func_parameter(
    "time_of_day",
    "'morning', 'afternoon' or 'any' (any time, either, they don't mind). Empty if not said or they named a time.",
)
@func_parameter(
    "exact_time",
    "A time they named, as HH:MM 24-hour ('2:30pm' is '14:30'; if they didn't say am or pm and it isn't clear, ask). Empty if not said.",
)
@func_parameter(
    "earliest",
    "'true' if they want the soonest time, any day ('as soon as possible', 'whenever'). Otherwise 'false'.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the time offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check the calendar.", 3), ("One more moment.", 3)],
)
def find_consultation_slots(
    conv: Conversation,
    flow: Flow,
    date: str,
    time_of_day: str,
    exact_time: str,
    earliest: str,
    wants_different_time: str,
):
    req = consults.request(conv)
    if not req["area"]:
        return (
            "Ask in one short question what the consultation is about, then call "
            f"update_consultation with it.\n\n{consults.state(conv, req)}"
        )
    before = (req["preferred_day"], req["time_of_day"], req["time_index"])
    retry = consults.take_when(conv, req, date, time_of_day, exact_time, earliest)
    if retry:
        consults.save(conv, req)
        return f"{retry}\n\n{consults.state(conv, req)}"
    changed = before != (req["preferred_day"], req["time_of_day"], req["time_index"])
    rejected = confirm.is_true(wants_different_time)
    if req["booked"] and not req["chosen"] and not changed and not rejected:
        consults.save(conv, req)
        return (
            "Nothing changed: the consultation is already booked for that. Ask if there's "
            f"anything else.\n\n{consults.state(conv, req)}"
        )
    if changed:
        req["rejected"], req["chosen"] = [], None
    elif rejected and req["chosen"]:
        req["rejected"] = req["rejected"] + [req["chosen"]]
        req["chosen"] = None
    return consults.next_step(conv, req)
