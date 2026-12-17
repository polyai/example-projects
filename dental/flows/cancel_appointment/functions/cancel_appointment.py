from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, connector_flows, idnv
from functions.handoff import required_handoff as handoff

KEY = "cancel"
API_ERROR_UTTERANCE = (
    "I'm sorry, I couldn't cancel that just now. I'll put you through to our scheduling team, "
    "who can help. One moment, please."
)


def done_line(appt: dict, today_) -> str:
    """'I've cancelled your treatment visit on Thursday the 5th. Is there anything else I can help
    with?'"""
    day = appointments.short_date(appt["date"], today_)
    when = "for tomorrow" if day == "tomorrow" else f"on {day}"
    return f"I've cancelled your {appointments.kind(appt['type'])} {when}. {appointments.ANYTHING_ELSE}"


@func_description(
    "Asks the caller to agree to cancelling this appointment now. Say its question word for word and wait. Return EVERY reply, including no, qualifications or uncertainty. Only the caller's agreement to that question lets it go ahead."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the exact proposal question this tool gave, without conditions. 'Okay' to it is agreement. 'no' if they said no to it. 'false' for a condition, a question or a change; empty when calling to get the question. Always call with every reply.",
)
@func_parameter("reason", "Why they're cancelling, if they said. Never ask for one.")
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just cancel that for you.", 3), ("Nearly there.", 3)],
)
def cancel_appointment(
    conv: Conversation, flow: Flow, caller_confirmed: str, reason: str
):
    off = connector_flows.switched_off(conv, "cancel_appointment")
    if off:
        return off
    if not idnv.is_verified(conv, idnv.LAX):
        return appointments.gate(conv, "cancel_appointment")
    appt = appointments.selected(conv)
    if not appt:
        return "First find out which appointment they want to cancel, then call choose_appointment."
    guard = appointments.cancel_confirmation(conv, appt, caller_confirmed, reason)
    if guard is not None:
        return guard

    try:
        api_client.cancel_appointment(conv, appt["id"], str(reason or "").strip())
    except Exception:
        conv.log.error("cancel_appointment failed", exc_info=True)
        conv.write_metric("CANCEL_FLOW_API_ERROR")
        return handoff(conv, "CANCEL_API_ERROR", API_ERROR_UTTERANCE)

    if str(reason or "").strip():
        conv.write_metric("CANCEL_REASON", str(reason).strip()[:100])
    conv.write_metric("CANCEL_FLOW_COMPLETED")
    conv.state.selected_appointment_id = ""
    conv.state.task = ""
    appointments.forget_readback(conv, KEY)
    conv.exit_flow()
    return appointments.done(done_line(appt, appointments.today(conv)), "CANCELLED")
