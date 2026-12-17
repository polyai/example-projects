from _gen import *  # <AUTO GENERATED>
from functions import dates, policy, tours


@func_description(
    "Find two free tour times. Call it once you know the day and time of day the caller prefers (or that any day suits), and again if they want a different day or time."
)
@func_parameter(
    "preferred_day",
    "The day as YYYY-MM-DD, worked out from the date guide. If what the caller said could be more than one day, ask first. Empty if any day suits.",
)
@func_parameter(
    "time_of_day",
    "'morning', 'afternoon', 'evening', or a time the caller asked for as 24-hour HH:MM (e.g. '16:00'). Empty if any time suits.",
)
def find_tour_slots(
    conv: Conversation, flow: Flow, preferred_day: str, time_of_day: str
):
    tour = tours.request(conv)
    if tour["ref"]:
        return (
            f"The tour is already booked ({tour['ref']}). Ask if there's anything else."
        )
    day = None
    if not dates.blank(preferred_day):
        day, error = dates.check_day(conv, preferred_day)
        if error:
            return f"{error}\n\n{tours.state(conv)}"
    error = tours.check_when(time_of_day)
    if error:
        return f"{error}\n\n{tours.state(conv)}"
    first, last = tours.window(conv)
    note = ""
    if day and not first <= day <= last:
        note = (
            f"Tours can be booked up to {policy.say_days(policy.tour_horizon_days(conv))} "
            f"ahead, so {dates.say_date(conv, day)} can't be booked yet; say so, then offer "
            "these. "
        )
        day = None
    picked = tours.pick(conv, day, time_of_day)
    if not picked:
        return (
            "No tour times are free in the coming days. Say so and offer to take a message for "
            "the leasing team (call start_message with topic='other')."
        )
    if day and not picked[0].startswith(day.isoformat()):
        note += f"Nothing is free on {dates.say_date(conv, day)}; say so, then offer these. "
    elif tours.parse_time(time_of_day) is not None and tours.parse_time(
        picked[0][11:16]
    ) != (tours.parse_time(time_of_day)):
        note += f"{tours.say_slot(conv, picked[0])} is the nearest free time; say so. "
    elif time_of_day and not tours.matches(picked[0], time_of_day):
        note += f"Nothing is free that {str(time_of_day).strip().lower()}; say so, then offer these. "
    tour["offered"] = list(dict.fromkeys(tour["offered"] + picked))
    tour["slot"] = ""
    tours.save(conv, tour)
    wanted = tours.parse_time(time_of_day)
    if day and wanted is not None and tours.parse_time(picked[0][11:16]) == wanted:
        # The exact time asked for is free: book it, don't make the caller choose again.
        return (
            f"{tours.say_slot(conv, picked[0])} is free, the time they asked for. Don't offer "
            f"other times: call book_tour with slot='{picked[0]}' now.\n\n{tours.state(conv)}"
        )
    spoken = tours.say_offer(conv, picked)
    return (
        f"{note}Offer both in one sentence: {spoken}. When they pick one, call book_tour with its "
        f"id ({', '.join(picked)}).\n\n{tours.state(conv)}"
    )
