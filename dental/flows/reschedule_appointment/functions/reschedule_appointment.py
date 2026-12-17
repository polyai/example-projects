from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, idnv
from functions.handoff import required_handoff as handoff

KEY = "move"
API_ERROR_UTTERANCE = (
    "I'm sorry, I couldn't move that appointment just now. I'll put you through to our "
    "scheduling team, who can help. One moment, please."
)


def done_line(appt: dict, slot: dict, today_) -> str:
    """'I've moved your treatment visit to Tuesday the 10th at 2pm. Is there anything else I can
    help with?'"""
    return (
        f"I've moved your {appointments.kind(appt['type'])} to "
        f"{appointments.short_date(slot['date'], today_)} at "
        f"{appointments.say_time(slot['start'])}. {appointments.ANYTHING_ELSE}"
    )


@func_description(
    "Asks the caller to agree to moving the appointment to this time now. Say its question word for word and wait. Return EVERY reply, including no, qualifications or uncertainty. Only the caller's agreement to that question lets it go ahead."
)
@func_parameter(
    "slot", "The new time, as 'YYYY-MM-DD HH:MM', exactly as find_new_time gave it."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the exact proposal question this tool gave, without conditions. 'Okay' to it is agreement. 'no' if they said no to it. 'false' for a condition, a question or a change; empty when calling to get the question. Always call with every reply.",
)
@func_parameter("reason", "Why they're moving it, if they said.")
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just move that for you.", 3), ("Nearly there.", 3)],
)
def reschedule_appointment(
    conv: Conversation, flow: Flow, slot: str, caller_confirmed: str, reason: str
):
    if not idnv.is_verified(conv, idnv.LAX):
        return appointments.gate(conv, "reschedule_appointment")
    appt = appointments.selected(conv)
    if not appt:
        return "First find out which appointment they want to move, then call choose_appointment."
    req = conv.state.move_request if isinstance(conv.state.move_request, dict) else {}
    parsed = appointments.parse_slot(slot)
    key = f"{parsed[0]} {parsed[1]}" if parsed else ""
    chosen = (
        (req.get("candidates") or {}).get(key)
        if req.get("appointment_id") == appt["id"]
        else None
    )
    if not chosen:
        offered = ", ".join(
            f"{appointments.say_time(s['start'])} {appointments.short_date(s['date'], appointments.today(conv))} [{k}]"
            for k, s in (req.get("candidates") or {}).items()
        )
        return (
            f"NOT MOVED: '{slot}' isn't one of the free times the last check returned "
            f"({offered or 'none'}). Offer one of those, or call find_new_time for another day "
            "or time."
        )

    if not appointments.search_is_current(conv, req.get("search"), "move"):
        appointments.invalidate_proposal(conv)
        return "NOT MOVED: these candidates belong to an earlier search or patient. Check availability again."
    if chosen.get("provider_id") != appt.get("provider_id"):
        appointments.invalidate_proposal(conv)
        return "NOT MOVED: the provider changed. Check availability again."
    today_ = appointments.today(conv)
    frame = {
        "action": "move",
        "patient": appointments.patient_frame(conv),
        "search": req["search"],
        "original": dict(appt),
        "slot": dict(chosen),
        "reason": str(reason or "").strip(),
    }
    line = appointments.proposal_line(conv, "move", chosen, appt["type"], appt)
    late = appointments.late_notice(conv, appt)
    guard = appointments.mutation_confirmation(
        conv,
        "move",
        frame,
        (late + " " if late else "") + line,
        caller_confirmed,
    )
    if guard is not None:
        return guard

    try:
        if not appointments.slot_is_free(
            conv, chosen["provider_id"], chosen["date"], chosen["start"]
        ):
            appointments.forget_readback(conv, KEY)
            return (
                "NOT MOVED: just taken. Say \"I'm sorry, that time's just been taken.\" and call "
                "find_new_time for that day again."
            )
        api_client.move_appointment(conv, appt["id"], chosen)
    except Exception:
        conv.log.error("move_appointment failed", exc_info=True)
        conv.write_metric("RESCHEDULE_FLOW_API_ERROR")
        return handoff(conv, "RESCHEDULE_API_ERROR", API_ERROR_UTTERANCE)

    if str(reason or "").strip():
        conv.write_metric("RESCHEDULE_REASON", str(reason).strip()[:100])
    conv.write_metric("RESCHEDULE_FLOW_COMPLETED")
    conv.state.visit_date = chosen["date"]
    conv.state.move_request = None
    conv.state.task = ""
    appointments.forget_readback(conv, KEY)
    conv.exit_flow()
    return appointments.done(done_line(appt, chosen, today_), "MOVED")
