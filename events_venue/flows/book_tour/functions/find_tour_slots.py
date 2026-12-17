from _gen import *  # <AUTO GENERATED>
from functions import connectors_calendar, dates, tours
from functions.handoff import required_handoff

CALENDAR_DOWN = (
    "I'm sorry, I can't check the tour calendar just now. Let me put you through to the events "
    "team. One moment please."
)


@func_description(
    "Find two free tour times. Call it once you know the day and time of day the caller prefers (or that any day suits), and again if they want a different day or time."
)
@func_parameter(
    "preferred_day",
    "The day as YYYY-MM-DD, from the date guide ('Saturday' is the next Saturday listed). Empty if any day suits.",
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
        return required_handoff(
            conv,
            "TOUR_TYPE_NOT_CAPTURED",
            "Sorry, I'm not sure which tour to book. Let me put you through to the events team. "
            "One moment please.",
        )
    if type_retry:
        tours.save(conv, tour)
        return f"{type_retry}\n\n{tours.state(conv)}"
    if not tours.load_types(conv, tour):
        tours.save(conv, tour)
        return required_handoff(conv, "API_ERROR", CALENDAR_DOWN)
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
            f"Tours can be booked from tomorrow up to two weeks ahead, so "
            f"{dates.say_date(conv, day)} can't be booked; say so, then offer these. "
        )
        day = None
    try:
        picked = tours.pick(conv, tour, day, part)
    except connectors_calendar.CalendarError:
        tours.save(conv, tour)
        return required_handoff(conv, "API_ERROR", CALENDAR_DOWN)
    if not picked:
        return (
            "No tour times are free in the next two weeks. Say so and offer to take a message for "
            "the events team (call start_message with topic='new_event')."
        )
    if day and not picked[0].startswith(day.isoformat()):
        note += f"Nothing is free on {dates.say_date(conv, day)}; say so, then offer these. "
    elif part in ("morning", "afternoon", "evening") and not any(
        tours.in_part(s, part) for s in picked
    ):
        when = f"on {dates.say_date(conv, day)}" if day else "soon"
        note += f"Nothing is free in the {part} {when}; say so, then offer these. "
    tour["offered"] = list(dict.fromkeys(tour["offered"] + picked))
    tour["slot"] = ""
    tours.save(conv, tour)
    spoken = " or ".join(tours.say_slot(conv, s) for s in picked)
    return (
        f"{note}Offer both in one sentence: {spoken}. When they pick one, call "
        f"book_tour with its id ({', '.join(picked)}).\n\n{tours.state(conv)}"
    )
