from _gen import *  # <AUTO GENERATED>
from functions import quotes


@func_description(
    "Find a callback time with a licensed agent: the day and time the caller asked for, or the next free one. Call it when they say when suits them, or ask for a different time."
)
@func_parameter(
    "date",
    "The day they asked for as YYYY-MM-DD, from the date guide. Empty for the earliest day.",
)
@func_parameter(
    "time_of_day",
    "'morning', 'afternoon', 'evening' or 'any'. Empty if they gave an exact time or didn't say.",
)
@func_parameter(
    "at_time",
    "An exact time they asked for as HH:MM, 24-hour (2pm is 14:00). If they didn't say am or pm and it isn't clear, ask. Empty if none.",
)
def find_callback_time(
    conv: Conversation, flow: Flow, date: str, time_of_day: str, at_time: str
):
    req = quotes.request(conv)
    if req["transferred"]:
        return "They've already been put through. Ask if there's anything else."
    previous = req["offer"] or ""
    asked_same = not any(str(v or "").strip() for v in (date, time_of_day, at_time))
    error = quotes.take_when(conv, req, date, time_of_day, at_time)
    if error:
        return f"{error} Then call find_callback_time again.\n\n{quotes.request_state(conv)}"
    req["call_later"] = True
    after = previous.replace("T", " ") if asked_same and previous else ""
    return quotes.offer_next(conv, req, new_time=True, after=after)
