from _gen import *  # <AUTO GENERATED>
from functions import api_client, consultations, idnv
from functions.changes import (
    CANCEL_PREFIX,
    cancel_fields,
    cancel_question,
    cancel_question_text,
)
from functions.handoff import handoff


@func_description(
    "Cancel the consultation, once the caller has said yes to cancelling it."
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
def cancel_consultation(
    conv: Conversation, flow: Flow, caller_confirmed: str, reason: str
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "cancel_consultation")
    booking = consultations.selected(conv)
    if not booking and conv.state.cancelled_text:
        return (
            f'Already cancelled; don\'t cancel again. Say: "{conv.state.cancelled_text}" Then ask '
            "if there's anything else."
        )
    if not booking:
        return "First find out which consultation they want to cancel, then call choose_consultation."
    key = CANCEL_PREFIX + booking["id"]
    if not consultations.readback_is_current(conv, key, cancel_fields(conv, booking)):
        return cancel_question(conv, booking)
    question = cancel_question_text(conv, booking)
    if not consultations.is_true(caller_confirmed):
        return consultations.ask_again(
            question,
            "On a yes or an 'okay', call cancel_consultation again with caller_confirmed='true'.",
        )

    late = consultations.is_late_notice(conv, booking)
    try:
        api_client.cancel_booking(conv, booking["id"], (reason or "").strip())
    except Exception:
        conv.log.error("cancel_booking failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't cancel that just now. Let me put you through to the front "
            "desk. One moment please.",
        )

    if reason and reason.strip():
        conv.write_metric("CANCEL_REASON", reason.strip()[:100])
    conv.write_metric("CANCEL_SUCCESSFUL")
    when = consultations.on_when(
        consultations.short_when(conv, booking["date"], booking["time"])
    )
    amount = consultations.deposit_dollars(conv)
    if late:
        deposit = f" The deposit is kept, as it's within {consultations.change_notice_hours(conv)} hours."
    else:
        deposit = f" Your {amount}-dollar deposit will be refunded." if amount else ""
    done = f"Your {consultations.label(booking['consultation_type'])} {when} is cancelled.{deposit}"
    conv.state.cancelled_text = done
    conv.state.selected_booking_id = ""
    consultations.forget_readback(conv, key)
    conv.exit_flow()
    return (
        f'CANCELLED. Say: "{done} Would you like to book a new time?" Then wait for the answer; '
        "if they want a new time, call start_booking."
    )
