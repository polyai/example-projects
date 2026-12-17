from _gen import *  # <AUTO GENERATED>
from functions import appointments, connectors_calendar
from functions.handoff import cant_finish


@func_description(
    "Get two free meeting times to offer, or save the time the caller picked from the two you offered. Call it whenever they say what day suits, pick a time, ask for another day or time of day, or say neither suits."
)
@func_parameter(
    "date",
    "The day they asked for as YYYY-MM-DD (use the date guide). Empty if not said or unchanged.",
)
@func_parameter(
    "time_of_day",
    "'morning', 'afternoon', 'evening' or 'any' if they said what time of day suits. Empty if not said or unchanged.",
)
@func_parameter(
    "earliest",
    "'true' if they want the soonest time, whatever the day. Otherwise 'false'.",
)
@func_parameter(
    "chosen_time",
    "The id (YYYY-MM-DDTHH:MM) of the offered time they picked, copied from the offer. 'neither' if they turned both down. Empty if they haven't picked.",
)
@func_parameter(
    "meeting_type",
    "Only once a tool has listed the kinds of meeting to choose from: the one the caller chose, as its title from that list or its length as they said it ('30 min meeting', '30 minutes'). Empty otherwise.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check the calendar.", 3), ("One more moment.", 3)],
)
def find_appointment_slots(
    conv: Conversation,
    flow: Flow,
    date: str,
    time_of_day: str,
    earliest: str,
    chosen_time: str,
    meeting_type: str,
):
    req = appointments.request(conv)
    refused = appointments.move_change_refused(req, type_value=meeting_type)
    if refused:
        return f"{refused}\n\n{appointments.state(conv, req)}"
    type_retry = appointments.take_type(req, meeting_type)
    if appointments.type_not_captured(req):
        appointments.save(conv, req)
        conv.write_metric("BOOKING_MEETING_TYPE_NOT_CAPTURED")
        return cant_finish(
            conv,
            "BOOKING_MEETING_TYPE_NOT_CAPTURED",
            "I'm not sure which meeting to book",
        )
    if type_retry:
        appointments.save(conv, req)
        return f"{type_retry}\n\n{appointments.state(conv, req)}"
    soonest = str(earliest or "").strip().lower() == "true"
    choice = appointments.clean(chosen_time)
    if choice and choice.lower() != "neither":
        picked = appointments.pick(req, choice)
        if not picked:
            offered = appointments.with_ids(conv, req["offered"]) or "nothing yet"
            return (
                f"chosen_time must be the id of a time offered ({offered}). Ask which of them "
                "they'd like, or what other day or time suits, then call find_appointment_slots "
                f"again.\n\n{appointments.state(conv, req)}"
            )
        req["chosen"] = picked
        return appointments.next_step(conv, req)
    before = (req["preferred_day"], req["time_of_day"])
    error = appointments.take_when(conv, req, date, time_of_day, soonest)
    if error:
        return error
    if not appointments.load_types(conv, req):
        return appointments.calendar_down(conv, req)
    gap = appointments.missing(req)
    if gap in ("service", "client status", "meeting type"):
        appointments.save(conv, req)
        return f"Not yet. {appointments.gap_line(conv, req, gap)}\n\n{appointments.state(conv, req)}"
    changed = before != (req["preferred_day"], req["time_of_day"])
    after = req["offered"] if not changed else None
    try:
        slots, note = appointments.find_slots(conv, req, after)
    except connectors_calendar.CalendarError:
        return appointments.calendar_down(conv, req)
    if not slots:
        req["offered"] = []
        appointments.save(conv, req)
        return (
            "No free times match that in the next three weeks. Ask for another day or time of "
            "day, or offer to take a message for the office (start_message)."
            f"\n\n{appointments.state(conv, req)}"
        )
    req["offered"], req["chosen"] = slots, None
    line = appointments.offer_line(conv, req, note)
    appointments.save(conv, req)
    return f"{line}\n\n{appointments.state(conv, req)}"
