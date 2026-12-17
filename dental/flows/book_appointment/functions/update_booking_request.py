from _gen import *  # <AUTO GENERATED>
from functions import appointments, idnv, policy


def _request(conv) -> dict:
    req = conv.state.booking_request
    if not isinstance(req, dict):
        req = {"type": "", "reason": "", "slots": {}}
    return dict(req)


@func_description(
    "Search the patient's own provider after clinical purpose/type and timing are known; repeat for changed timing. Generic booking/timing gives no visit type: ask purpose first, never default to Toothache visit. Only returned candidates establish availability."
)
@func_parameter(
    "appointment_type",
    "Caller-grounded type: Toothache visit (pain, a broken tooth, a lost filling, swelling), Treatment visit (planned work such as a filling or crown), Check-up and cleaning (routine). Unknown: empty; ask purpose, never infer from booking/timing. A tooth or treatment named alone without saying it hurts or was already planned: empty.",
)
@func_parameter(
    "reason",
    "Clinical purpose in caller's words; empty if absent. Generic booking/timing is not a purpose.",
)
@func_parameter(
    "date_from",
    "The day they want as YYYY-MM-DD, worked out from the date guide. With earliest true: the first day they'd accept, empty for from now. A weekday that could be this week or next: ask which first. Empty if they haven't said when.",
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
def update_booking_request(
    conv: Conversation,
    flow: Flow,
    appointment_type: str,
    reason: str,
    date_from: str,
    preferred_time: str,
    period: str,
    earliest: str,
):
    if not idnv.is_verified(conv, idnv.LAX):
        return appointments.gate(conv, "book_appointment")
    if conv.state.booked_appointment_id:
        return (
            "ALREADY BOOKED: this appointment is booked; don't book it again. For another one, "
            "call start_booking_flow."
        )

    criteria = {
        "date_from": date_from,
        "time": preferred_time,
        "period": period,
        "earliest": appointments.is_true(earliest),
    }
    search = appointments.begin_search(conv, "booking", criteria)
    req = _request(conv)
    req["slots"] = {}  # invalidate pre-contract state as well
    req["candidates"] = {}
    req["search"] = search
    conv.state.booking_request = req
    said_type = str(appointment_type or "").strip()
    new_type = appointments.normalise_type(said_type, conv)
    if new_type:
        req["type"] = new_type
    if str(reason or "").strip():
        req["reason"] = str(reason).strip()[:200]
    conv.state.booking_request = req
    if not req["type"] and req["reason"]:
        return (
            f"NO TYPE YET: they've said what it's about ({req['reason']}) but not whether it's new. "
            "Ask whether it's a new problem or a treatment visit on something they've already been seen "
            "for, then call update_booking_request again with the type."
        )
    if not req["type"]:
        types = policy.appointment_types(conv)
        if not types:
            return (
                "NO TYPE YET. Unless they've said, ask \"What's the appointment for?\" and work "
                "the type out from the answer. Then call update_booking_request again with it."
            )
        head = (
            f"NOT A TYPE: '{said_type}' isn't one of the types we book by phone."
            if said_type
            else "NO TYPE YET."
        )
        return (
            f"{head} The types: {policy.say_list(types, 'or')}. Unless they've said, ask "
            '"What\'s the appointment for?" and work the type out from the answer. Then call '
            "update_booking_request again with one of those. Anything else: offer the scheduling "
            "team."
        )
    if not appointments.is_true(earliest) and not str(date_from or "").strip():
        # The caller chooses between the earliest and a day; the model never picks for them.
        return appointments.ask(conv, appointments.WHEN_QUESTION, "when")
    checked = appointments.search_criteria(
        conv, date_from, "", preferred_time, period, earliest
    )
    if isinstance(checked, str):
        return checked

    patient = idnv.customer(conv) or {}
    try:
        found = appointments.availability(
            conv, patient.get("provider_id", ""), checked, "BOOKING_NO_SLOTS_AVAILABLE"
        )
    except Exception:
        conv.log.error("open_slots failed", exc_info=True)
        conv.write_metric("BOOKING_FLOW_API_ERROR")
        return {
            "status": "availability_not_checked",
            "content": "NOT CHECKED: the appointment system did not answer. Availability is unknown, not empty; no appointment changed. Say: \"I'm sorry, I can't see the appointment diary just now.\" Then offer to put them through to the scheduling team; if they accept, hand the call off. Preserve the caller's provider and timing restrictions.",
        }

    # Present one earliest option while retaining the validated search for later choices.
    if found.get("candidate_kind") == "earliest" and found["slots"]:
        found = dict(found)
        found["text"] = (
            found["first_candidate_text"]
            + "No appointment has been selected or authorized. Do not describe this candidate "
            "or ask your own question about it: call book_appointment now with its exact key and "
            "caller_confirmed empty. Its code-issued proposal is the single offer and permission "
            "question; a search request is not consent."
        )
    # The write takes only a time this lookup returned (Builder Knowledge examples/booking).
    req["candidates"] = {appointments.slot_key(s): s for s in found["slots"]}
    conv.state.booking_request = req
    if found["slots"]:
        conv.write_metric("BOOKING_FLOW_SLOTS_OFFERED")
    if found["slots"]:
        if found.get("candidate_kind") == "earliest":
            return found["text"]
        return f"{found['text']} Candidate search only. If a returned candidate matches the caller's already chosen exact date/time, call book_appointment now with its exact key and caller_confirmed empty for the sole booking/change-permission question. Otherwise ask which candidate fits. Never invent a permission question before the code-issued proposal."
    return found["text"]
