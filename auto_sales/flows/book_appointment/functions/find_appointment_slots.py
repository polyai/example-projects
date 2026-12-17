from _gen import *  # <AUTO GENERATED>
from functions import appointments, dates, policy


@func_description(
    "Find two free times for the test drive or appraisal. Call it once you know the day the caller prefers (or that any day suits), and again if they want a different day or time."
)
@func_parameter(
    "preferred_day",
    "The day the caller wants as YYYY-MM-DD, worked out from the date guide ('Thursday' is the next Thursday in the guide). If what they said could be more than one day, ask first. Empty if any day suits.",
)
@func_parameter(
    "time_of_day",
    "One of: morning (before noon), afternoon (after noon, before 5pm), evening (5pm on), any. Empty or 'any' if they gave no time of day.",
)
@func_parameter(
    "exact_time",
    "A specific time the caller asked for, as 24-hour HH:MM (e.g. '17:30'). If they didn't say am or pm and it isn't clear, ask. Empty if they gave no specific time.",
)
def find_appointment_slots(
    conv: Conversation,
    flow: Flow,
    preferred_day: str,
    time_of_day: str,
    exact_time: str,
):
    appt = appointments.request(conv)
    if appt["ref"]:
        return f"It's already booked ({appt['ref']}). Ask if there's anything else."
    day = None
    if not dates.blank(preferred_day):
        day, error = dates.check_day(conv, preferred_day)
        if error:
            return f"{error}\n\n{appointments.state(conv)}"
    part = "any" if dates.blank(time_of_day) else dates.time_of_day(time_of_day)
    if part is None:
        return (
            "time_of_day must be one of: morning, afternoon, evening, any. Call again with one "
            "of those (or empty)."
        )
    wanted = None
    if not dates.blank(exact_time):
        wanted = dates.hhmm(exact_time)
        if wanted is None:
            return dates.NOT_A_TIME
    first, last = appointments.window(conv)
    note = ""
    if day and not first <= day <= last:
        ahead = policy.booking_horizon_days(conv)
        note = (
            f"Tell the caller: 'Test drives and appraisals can be booked up to {ahead} days "
            f"ahead, so {dates.say_date(conv, day)} can't be booked yet.' Then offer these. "
        )
        day = None
    picked = appointments.pick(conv, day, part, wanted)
    if not picked:
        return (
            "No times are free in the days we can book. Say so and offer to take a message for the "
            "sales team (call start_message with topic='other')."
        )
    first_time = appointments.slot_time(picked[0])
    if day and not picked[0].startswith(day.isoformat()):
        note += f"Nothing is free on {dates.say_date(conv, day)}; say so, then offer these. "
    elif wanted is not None and first_time != wanted:
        note += f"{appointments.say_slot(conv, picked[0])} is the nearest free time; say so. "
    elif wanted is None and not appointments.matches(picked[0], part):
        note += f"Nothing is free that {part}; say so, then offer these. "
    appt["offered"] = list(dict.fromkeys(appt["offered"] + picked))
    appt["slot"] = ""
    appointments.save(conv, appt)
    if day and wanted is not None and first_time == wanted:
        # The exact time asked for is free: take it, don't make the caller choose again.
        return (
            f"{appointments.say_slot(conv, picked[0])} is free, the time they asked for. Don't "
            f"offer other times: call book_appointment with slot_date='{picked[0][:10]}' and "
            f"slot_time='{picked[0][11:16]}' now.\n\n{appointments.state(conv)}"
        )
    spoken = appointments.say_offer(conv, picked)
    ids = ", ".join(f"slot_date {s[:10]} slot_time {s[11:16]}" for s in picked)
    return (
        f"{note}Offer both in one sentence: {spoken}. When they pick one, call book_appointment "
        f"with its slot_date and slot_time ({ids}).\n\n{appointments.state(conv)}"
    )
