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
    "Search the existing appointment's provider for the caller's new timing (a day, a day and time, a range of days such as a whole week, or the earliest); repeat for changed timing. Only returned candidates establish availability."
)
@func_parameter(
    "date_from",
    "The day they want as YYYY-MM-DD, worked out from the date guide (for 'the week after my appointment', that week's Monday, from the appointment's date). With earliest true: the first day they'd accept, empty for from now. A weekday that could be this week or next, or a week relative to something you don't know the date of (a holiday, a trip): ask first. Empty if they haven't said when.",
)
@func_parameter(
    "date_to",
    "The last day of a range they'd accept (a whole week: its Sunday), as YYYY-MM-DD. Empty for one day, or with earliest true for no limit.",
)
@func_parameter(
    "preferred_time",
    "A clock time they asked for, as 24-hour HH:MM (2pm is 14:00); empty if they didn't give one. Never invent one.",
)
@func_parameter(
    "period",
    "Exactly one of morning, afternoon, evening or any: the part of the day they want. any when they didn't say. Keep a part of the day they gave earlier unless they change it.",
)
@func_parameter(
    "earliest",
    "true only if the caller asked for the earliest or first available time (dates optional, as limits); otherwise false.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just check what we've got.", 3), ("Nearly there.", 3)],
)
def find_new_time(
    conv: Conversation,
    flow: Flow,
    date_from: str,
    date_to: str,
    preferred_time: str,
    period: str,
    earliest: str,
):
    if not idnv.is_verified(conv, idnv.LAX):
        return appointments.gate(conv, "reschedule_appointment")
    search = appointments.begin_search(
        conv,
        "move",
        {
            "date_from": date_from,
            "date_to": date_to,
            "time": preferred_time,
            "period": period,
            "earliest": appointments.is_true(earliest),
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
    if not appointments.is_true(earliest) and not str(date_from or "").strip():
        return appointments.ask(conv, appointments.MOVE_WHEN_QUESTION, "when")
    checked = appointments.search_criteria(
        conv, date_from, date_to, preferred_time, period, earliest
    )
    if isinstance(checked, str):
        return checked

    try:
        found = appointments.availability(
            conv, appt.get("provider_id", ""), checked, "RESCHEDULE_NO_SLOTS_AVAILABLE"
        )
    except Exception:
        conv.log.error("open_slots failed", exc_info=True)
        conv.write_metric("RESCHEDULE_FLOW_API_ERROR")
        return {
            "status": "availability_not_checked",
            "content": "NOT CHECKED: the appointment system did not answer. Availability is unknown, not empty; no appointment changed. Say: \"I'm sorry, I can't see the appointment diary just now.\" Then offer to put them through to the scheduling team; if they accept, hand the call off. Preserve the caller's provider and timing restrictions.",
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
