from _gen import *  # <AUTO GENERATED>
from functions import api_client, bookings, idnv
from functions.handoff import handoff

READBACK_PREFIX = "cancel:"
ON_YES = (
    "On a yes or an 'okay', call cancel_booking again with caller_confirmed='true'."
)


def cancel_fields(conv, booking: dict) -> list[tuple[str, str]]:
    return [("booking", bookings.describe(conv, booking))]


def cancel_question_text(conv, booking: dict) -> str:
    """'Shall I cancel your men's cut with Theo on Friday the 16th at 3pm'."""
    return (
        f"Shall I cancel your {bookings.label(booking['service'])} with "
        f"{bookings.stylist_name(booking['stylist'])} "
        f"{bookings.short_when(conv, booking['date'], booking['time'])}"
    )


def cancel_state(conv, booking: dict) -> str:
    return bookings.call_state(
        conv,
        ["Task: cancel a booking", f"Booking: {bookings.describe(conv, booking)}"],
        "Wait for the answer to cancelling it. A yes or an 'okay' is a yes. A hedge or a question "
        "back: answer it, then call cancel_booking with caller_confirmed='false' and ask the "
        "question it gives.",
    )


def cancel_question(conv, booking: dict) -> str:
    """Record the readback and give the question, led by the policy when late."""
    key = READBACK_PREFIX + booking["id"]
    bookings.readback_changes(conv, key, cancel_fields(conv, booking))
    ask = bookings.ask_yes_no(
        cancel_question_text(conv, booking),
        lead=bookings.late_notice_line(conv, booking),
    )
    return (
        f"{ask} On a yes or an 'okay', call cancel_booking with caller_confirmed='true'.\n\n"
        + cancel_state(conv, booking)
    )


@func_description("Cancel the booking, once the caller has said yes to cancelling it.")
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
def cancel_booking(conv: Conversation, flow: Flow, caller_confirmed: str, reason: str):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "cancel_booking")
    booking = bookings.selected(conv)
    if not booking and conv.state.cancelled_text:
        return (
            f'Already cancelled; don\'t cancel again. Say: "{conv.state.cancelled_text}" Then ask '
            "if there's anything else."
        )
    if not booking:
        return "First find out which booking they want to cancel, then call choose_booking."
    key = READBACK_PREFIX + booking["id"]
    if not bookings.readback_is_current(conv, key, cancel_fields(conv, booking)):
        return cancel_question(conv, booking)
    if not bookings.is_true(caller_confirmed):
        return bookings.ask_again(cancel_question_text(conv, booking), ON_YES)

    try:
        api_client.cancel_booking(conv, booking["id"], (reason or "").strip())
    except Exception:
        conv.log.error("cancel_booking failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't cancel that just now. Let me put you through to the salon "
            "team. One moment please.",
        )

    if reason and reason.strip():
        conv.write_metric("CANCEL_REASON", reason.strip()[:100])
    conv.write_metric("CANCEL_SUCCESSFUL")
    done = (
        f"Your {bookings.label(booking['service'])} with {bookings.stylist_name(booking['stylist'])} "
        f"{bookings.short_when(conv, booking['date'], booking['time'])} is cancelled."
    )
    conv.state.cancelled_text = done
    conv.state.selected_booking_id = ""
    bookings.forget_readback(conv, key)
    conv.exit_flow()
    return (
        f'CANCELLED: the booking is cancelled. Say: "{done} Would you like to book a new time?" '
        "Then, if they want a new time, call start_booking."
    )
