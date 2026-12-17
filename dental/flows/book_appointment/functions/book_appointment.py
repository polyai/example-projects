from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, idnv, policy
from functions.handoff import required_handoff as handoff

KEY = "booking"
API_ERROR_UTTERANCE = (
    "I'm sorry, I couldn't complete that booking just now. I'll put you through to our "
    "scheduling team, who can help. One moment, please."
)


def done_line(appt: dict, today_, guardian: str = "") -> str:
    """'You're all booked in to see Dr. Smith on Thursday the 5th at 3:30pm. Is there
    anything else I can help with?' For a patient under 18, who must come with them
    (policy_adult_present_required) before the offer of more help."""
    return (
        f"You're all booked in to see {appt['provider']} "
        f"{appointments.on_date(appt['date'], today_)} at {appointments.say_time(appt['start'])}. "
        f"{guardian + ' ' if guardian else ''}{appointments.ANYTHING_ELSE}"
    )


@func_description(
    "Asks the caller to agree to booking this time now. Say its question word for word and wait. Return EVERY reply, including no, qualifications or uncertainty. Only the caller's agreement to that question lets it go ahead."
)
@func_parameter(
    "slot",
    "The time they picked, as 'YYYY-MM-DD HH:MM', exactly as update_booking_request gave it.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the exact proposal question this tool gave, without conditions. 'Okay' to it is agreement. 'no' if they said no to it. 'false' for a condition, a question or a change; empty when calling to get the question. Always call with every reply.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just book that in.", 3), ("Nearly there.", 3)],
)
def book_appointment(conv: Conversation, flow: Flow, slot: str, caller_confirmed: str):
    if not idnv.is_verified(conv, idnv.LAX):
        return appointments.gate(conv, "book_appointment")
    if conv.state.booked_appointment_id:
        return "ALREADY BOOKED: don't book it again. For another appointment, call start_booking_flow."
    req = (
        conv.state.booking_request
        if isinstance(conv.state.booking_request, dict)
        else {}
    )
    if not req.get("type"):
        return (
            'NOT BOOKED: no appointment type yet. Ask "What\'s the appointment for?", then call '
            "update_booking_request."
        )
    parsed = appointments.parse_slot(slot)
    key = f"{parsed[0]} {parsed[1]}" if parsed else ""
    chosen = (req.get("candidates") or {}).get(key)
    if not chosen:
        offered = ", ".join(
            f"{appointments.say_time(s['start'])} {appointments.short_date(s['date'], appointments.today(conv))} [{k}]"
            for k, s in (req.get("candidates") or {}).items()
        )
        return (
            f"NOT BOOKED: '{slot}' isn't one of the free times the last check returned "
            f"({offered or 'none'}). Offer one of those, or call update_booking_request for "
            "another day or time."
        )

    if not appointments.search_is_current(conv, req.get("search"), "booking"):
        appointments.invalidate_proposal(conv)
        return "NOT BOOKED: these candidates belong to an earlier search or patient. Check availability again."
    today_ = appointments.today(conv)
    frame = {
        "action": "book",
        "patient": appointments.patient_frame(conv),
        "search": req["search"],
        "slot": dict(chosen),
        "type": req["type"],
        "reason": req.get("reason", ""),
    }
    guard = appointments.mutation_confirmation(
        conv,
        "book",
        frame,
        appointments.proposal_line(conv, "book", chosen, req["type"]),
        caller_confirmed,
    )
    if guard is not None:
        return guard

    patient = idnv.customer(conv) or {}
    try:
        if not appointments.slot_is_free(
            conv, chosen["provider_id"], chosen["date"], chosen["start"]
        ):
            appointments.forget_readback(conv, KEY)
            day_slots = appointments.open_slots(
                conv, date.fromisoformat(chosen["date"]), chosen["provider_id"], 1
            )
            req["candidates"] = {
                **(req.get("candidates") or {}),
                **{appointments.slot_key(s): s for s in day_slots},
            }
            req["candidates"].pop(key, None)
            conv.state.booking_request = req
            times = ", ".join(
                f"{appointments.say_time(s['start'])} [{appointments.slot_key(s)}]"
                for s in day_slots
            )
            return (
                f"NOT BOOKED: just taken. Free that day: {times or 'none'}. Say \"I'm sorry, "
                "that time's just been taken.\" and offer one or two of these, or ask about "
                "another day."
            )
        appt = api_client.create_appointment(
            conv, patient["id"], chosen, req["type"], req.get("reason", "")
        )
    except Exception:
        conv.log.error("create_appointment failed", exc_info=True)
        conv.write_metric("BOOKING_FLOW_API_ERROR")
        return handoff(conv, "BOOKING_API_ERROR", API_ERROR_UTTERANCE)

    conv.state.booked_appointment_id = appt["id"]
    conv.state.visit_date = appt["date"]
    conv.state.booking_request = None
    conv.state.task = ""
    conv.write_metric("BOOKING_FLOW_APPOINTMENT_BOOKED")
    appointments.forget_readback(conv, KEY)
    conv.exit_flow()
    guardian = policy.guardian_line(conv, patient.get("dob", ""), today_)
    return appointments.done(
        appointments.for_patient(conv, done_line(appt, today_, guardian)), "BOOKED"
    )
