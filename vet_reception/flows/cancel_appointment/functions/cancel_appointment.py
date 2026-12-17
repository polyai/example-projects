from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, idnv
from functions.handoff import handoff

READBACK_PREFIX = "cancel:"


def cancel_fields(conv, appointment: dict) -> list[tuple[str, str]]:
    return [("appointment", appointments.describe(conv, appointment))]


def cancel_question_text(conv, appointment: dict) -> str:
    """'Shall I cancel Mochi's checkup on Friday the 16th at 10am'."""
    when = appointments.short_when(conv, appointment["date"], appointment["time"])
    if not when.startswith(("today", "tomorrow")):
        when = f"on {when}"
    return f"Shall I cancel {appointments.short_describe(appointment)} {when}"


def cancel_state(conv, appointment: dict) -> str:
    return appointments.call_state(
        conv,
        [
            "Task: cancel an appointment",
            f"Appointment: {appointments.describe(conv, appointment)}",
        ],
        "Wait for the answer to cancelling it. A yes or an 'okay' is a yes. A hedge or a question "
        "back: answer it, then call cancel_appointment with caller_confirmed='false' and ask the "
        "question it gives.",
    )


def cancel_question(conv, appointment: dict, lead_notice: bool = True) -> str:
    """Record the readback and give the question."""
    key = READBACK_PREFIX + appointment["id"]
    appointments.readback_changes(conv, key, cancel_fields(conv, appointment))
    lead = appointments.late_notice_line(conv, appointment) if lead_notice else ""
    ask = appointments.ask_yes_no(cancel_question_text(conv, appointment), lead=lead)
    return (
        f"{ask} On a yes or an 'okay', call cancel_appointment with caller_confirmed='true'.\n\n"
        + cancel_state(conv, appointment)
    )


@func_description(
    "Cancel the pet's appointment, once the caller has said yes to cancelling it."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_parameter(
    "reason", "Why they're cancelling, if they said. Empty string otherwise."
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, cancelling that now.", 3), ("Just a moment.", 3)],
)
def cancel_appointment(
    conv: Conversation, flow: Flow, caller_confirmed: str, reason: str
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "cancel_appointment")
    appointment = appointments.selected(conv)
    if not appointment and conv.state.cancelled_text:
        return (
            f'Already cancelled; don\'t cancel again. Say: "{conv.state.cancelled_text}" Then ask '
            "if there's anything else."
        )
    if not appointment:
        return "First find out which appointment they want to cancel, then call choose_appointment."
    key = READBACK_PREFIX + appointment["id"]
    if not appointments.readback_is_current(
        conv, key, cancel_fields(conv, appointment)
    ):
        return cancel_question(conv, appointment)
    if not appointments.is_true(caller_confirmed):
        return appointments.ask_again(
            cancel_question_text(conv, appointment),
            "On a yes or an 'okay', call cancel_appointment again with caller_confirmed='true'.",
        )

    try:
        api_client.cancel_appointment(conv, appointment["id"], (reason or "").strip())
    except Exception:
        conv.log.error("cancel_appointment failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't cancel that just now. Let me put you through to the front "
            "desk. One moment please.",
        )

    if reason and reason.strip():
        conv.write_metric("CANCEL_REASON", reason.strip()[:100])
    conv.write_metric("CANCEL_SUCCESSFUL")
    when = appointments.short_when(conv, appointment["date"], appointment["time"])
    if not when.startswith(("today", "tomorrow")):
        when = f"on {when}"
    what = appointments.short_describe(appointment)
    done = f"{what[0].upper()}{what[1:]} {when} is cancelled."
    conv.state.cancelled_text = done
    conv.state.selected_appointment_id = ""
    appointments.forget_readback(conv, key)
    conv.exit_flow()
    return (
        f'CANCELLED. Say: "{done} Would you like to book a new time?" Then wait for the answer; '
        "if they want a new time, call start_booking."
    )
