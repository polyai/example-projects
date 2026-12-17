from _gen import *  # <AUTO GENERATED>
from functions import connectors_calendar, dates, tours
from functions.handoff import required_handoff as handoff

CALENDAR_DOWN = (
    "I'm sorry, I can't check the tour calendar just now. Let me put you through to the front "
    "desk. One moment please."
)


@func_description(
    "Find free tour times. Call it once you know the day and time of day the caller prefers (or that any day suits), and again if they want a different day or time."
)
@func_parameter(
    "preferred_day",
    "The day as YYYY-MM-DD, from the date guide ('Thursday' is the next Thursday listed). Empty if any day suits.",
)
@func_parameter(
    "time_of_day", "'morning', 'afternoon', or 'any' (or empty) if either suits."
)
@func_parameter(
    "tour_type",
    "Only once a tool has listed the kinds of tour to choose from: the one the caller chose, as its title from that list or its length as they said it ('30 min tour', '30 minutes'). Empty otherwise.",
)
def find_tour_slots(
    conv: Conversation, flow: Flow, preferred_day: str, time_of_day: str, tour_type: str
):
    tour = tours.request(conv)
    if tour["ref"]:
        return (
            f"The tour is already booked ({tour['ref']}). Ask if there's anything else."
        )
    type_retry = tours.take_type(tour, tour_type)
    if tours.type_not_captured(tour):
        tours.save(conv, tour)
        conv.write_metric("TOUR_TYPE_NOT_CAPTURED")
        return handoff(
            conv,
            "TOUR_TYPE_NOT_CAPTURED",
            "Sorry, I'm not sure which tour to book. Let me put you through to the front desk. "
            "One moment please.",
        )
    if type_retry:
        tours.save(conv, tour)
        return f"{type_retry}\n\n{tours.state(conv)}"
    if not tours.load_types(conv, tour):
        tours.save(conv, tour)
        return handoff(conv, "API_ERROR", CALENDAR_DOWN)
    if tour["types"] and not tour["type"]:
        tours.save(conv, tour)
        return (
            f"Not yet. Ask which kind of tour they'd like: {tours.say_types(tour['types'])}. Then "
            f"call find_tour_slots with tour_type set to the one they choose, and the day and "
            f"time of day they've said.\n\n{tours.state(conv)}"
        )
    part = str(time_of_day or "").strip().lower()
    if part and dates.time_of_day(part) is None:
        return (
            "time_of_day must be morning, afternoon or any. Ask the caller if it isn't clear, "
            f"then call again.\n\n{tours.state(conv)}"
        )
    day = None
    if not dates.blank(preferred_day):
        day, error = dates.check_day(conv, preferred_day)
        if error:
            return f"{error}\n\n{tours.state(conv)}"
    first, last = tours.window(conv)
    note = ""
    if day and not first <= day <= last:
        note = (
            f"Tours can be booked from tomorrow up to three weeks ahead, so "
            f"{dates.say_date(conv, day)} can't be booked; say so, then offer this. "
        )
        day = None
    try:
        picked = tours.pick(conv, tour, day, part)
    except connectors_calendar.CalendarError:
        tours.save(conv, tour)
        return handoff(conv, "API_ERROR", CALENDAR_DOWN)
    if not picked:
        return (
            "No tour times are free in the next three weeks. Say so and offer to take a message "
            "for the director (call start_message with topic='other')."
        )
    if day and not picked[0].startswith(day.isoformat()):
        note += (
            f"Tours run on Tuesdays, Wednesdays and Thursdays, and nothing is free on "
            f"{dates.say_date(conv, day)}; say so, then offer this. "
        )
    elif part in ("morning", "afternoon", "evening") and not tours.in_part(
        picked[0], part
    ):
        when = f"on {dates.say_date(conv, day)}" if day else "soon"
        note += f"Nothing is free in the {part} {when}; say so, then offer this. "
    tour["offered"] = list(dict.fromkeys(tour["offered"] + picked))
    tour["slot"] = ""
    tours.save(conv, tour)
    first_said = tours.say_slot(conv, picked[0])
    second = (
        f" Only if that doesn't suit, offer {tours.say_slot(conv, picked[1])} (id {picked[1]})."
        if len(picked) > 1
        else ""
    )
    return (
        f"{note}Offer {first_said} and ask if it suits (id {picked[0]}).{second} When they pick "
        f"one, call book_tour with its id and caller_confirmed='false': a yes to the time is "
        f"not the yes to the booking question, which book_tour gives you next.\n\n{tours.state(conv)}"
    )
