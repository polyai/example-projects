from _gen import *  # <AUTO GENERATED>
from functions import appointments, idnv


def move_request(conv) -> dict:
    req = conv.state.move_request
    if (
        not isinstance(req, dict)
        or req.get("appointment_id") != conv.state.selected_appointment_id
    ):
        req = {"appointment_id": conv.state.selected_appointment_id or "", "slots": {}}
    return dict(req)


@func_description(
    "Search the existing appointment provider for the caller's new timing (a day, a day and time, the earliest, or a whole week); repeat for changed timing. Only returned candidates establish availability."
)
@func_parameter(
    "preferred_date",
    "The day they want as YYYY-MM-DD, worked out from the date guide; 'earliest' only if they asked for the earliest or have no day in mind. Empty if they haven't said when, or with week_before/week_after; with week_of_date, any day in that week.",
)
@func_parameter(
    "preferred_time",
    "The clock time they asked for as 24-hour HH:MM (2pm is 14:00); empty if none. Never invent one.",
)
@func_parameter(
    "preferred_period",
    "Part of the day they asked for: morning, afternoon, evening, or any (none said).",
)
@func_parameter(
    "date_from",
    "With 'earliest' only: the first day they'd accept, as YYYY-MM-DD (\"after the 5th\" is the 6th). Empty if none.",
)
@func_parameter(
    "relative_week",
    "Any day in a whole week: week_after or week_before the appointment they're moving (preferred_date empty), or week_of_date for a week given by a date ('the week of the 7th'; preferred_date is a day in it). A week tied to something else (a holiday, a trip): ask for a date in it. Otherwise none.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just check what we've got.", 3), ("Nearly there.", 3)],
)
def find_new_time(
    conv: Conversation,
    flow: Flow,
    preferred_date: str,
    preferred_time: str,
    preferred_period: str,
    date_from: str,
    relative_week: str,
):
    if not idnv.is_verified(conv, idnv.STRICT):
        return appointments.gate(conv, "reschedule_appointment")
    criteria, problem = appointments.search_criteria(
        conv, preferred_date, preferred_time, preferred_period, date_from
    )
    week, week_problem = appointments.enum_value(
        relative_week, appointments.RELATIVE_WEEKS, "relative_week"
    )
    search = appointments.begin_search(
        conv,
        "move",
        {
            "date": preferred_date,
            "time": preferred_time,
            "period": preferred_period,
            "date_from": date_from,
            "relative_week": relative_week,
        },
    )
    req = move_request(conv)
    req["slots"] = {}
    req["candidates"] = {}
    req["search"] = search
    conv.state.move_request = req
    appt = appointments.selected(conv)
    if not appt:
        return "First find out which appointment they want to move, then call choose_appointment."
    if problem or week_problem or criteria is None:
        return problem or week_problem
    date_range = None
    if week == "week_of_date":
        if criteria["mode"] != "day":
            return (
                "NOT CHECKED: with week_of_date, pass preferred_date as YYYY-MM-DD for any day "
                "in that week, and leave date_from empty. Call again."
            )
        date_range = appointments.relative_week_range(appt, week, criteria["day"])
    elif week != "none":
        if criteria["mode"] != "none" or criteria["lower"]:
            return (
                "NOT CHECKED: relative_week names the whole week, so leave preferred_date and "
                "date_from empty with it. Call again."
            )
        date_range = appointments.relative_week_range(appt, week)
    elif criteria["mode"] == "none":
        return appointments.ask(conv, appointments.MOVE_WHEN_QUESTION, "when")

    try:
        found = appointments.availability(
            conv,
            appt.get("provider_id", ""),
            criteria,
            handoff_reason="RESCHEDULE_NO_SLOTS_AVAILABLE",
            date_range=date_range,
        )
    except Exception:
        conv.log.error("open_slots failed", exc_info=True)
        conv.write_metric("RESCHEDULE_FLOW_API_ERROR")
        return {
            "status": "availability_not_checked",
            "content": "NOT CHECKED: the appointment system did not answer. Availability is unknown, not empty. Preserve the caller's provider and timing restrictions; no appointment changed. Say: \"I'm sorry, I can't see the appointment diary just now.\" Then offer to put them through to the scheduling team; if they accept, hand the call off.",
        }
    # The appointment's own time is never a new time for it.
    slots = [
        s
        for s in found["slots"]
        if (s["date"], s["start"]) != (appt["date"], appt["start"])
    ]
    # The write takes only a time this lookup returned (Builder Knowledge examples/booking).
    req["candidates"] = {appointments.slot_key(s): s for s in slots}
    conv.state.move_request = req
    if slots:
        conv.write_metric("RESCHEDULE_FLOW_SLOT_OFFERED")
        return f"{found['text']} Candidate search only. If a returned candidate matches the caller's already chosen exact date/time, call reschedule_appointment now with its exact key and caller_confirmed empty for the sole booking/change-permission question. Otherwise ask which candidate fits. Never invent a permission question before the code-issued proposal."
    return found["text"]
