from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv, stays
from functions.choose_reservation import reservation_details
from functions.handoff import required_handoff as handoff

READBACK_PREFIX = "cancel:"
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call cancel_reservation again with "
    "caller_confirmed='true'."
)


def cancel_fields(conv, reservation: dict) -> list[tuple[str, str]]:
    return [("reservation", stays.describe(conv, reservation))]


def cancel_question_text(conv, reservation: dict) -> str:
    """'Shall I cancel the Double Queen arriving Monday the 9th for 3 nights'."""
    return f"Shall I cancel {stays.short_describe(conv, reservation)}"


def late_cancel_line(conv, reservation: dict) -> str:
    """Past the free deadline: nothing is cancelled; the charge is said and the manager offered."""
    rates, _total = stays.reservation_total(conv, reservation)
    conv.state.late_cancel_reservation_id = reservation["id"]
    return (
        f"NOT CANCELLED: the free cancellation deadline for {stays.describe(conv, reservation)} "
        f"was {stays.say_deadline(conv, reservation)}, so {stays.late_cancel_cost(conv, rates[0])}. "
        'Tell the caller that, then ask: "Would you like me to pass '
        'a request to the front desk manager to review it?" Never cancel it, waive or discount '
        "the charge, or promise a refund. If they want the manager, call start_message with "
        "reason 'late_cancel_review'.\n\n" + reservation_details(conv, reservation)
    )


def cancel_question(conv, reservation: dict):
    """Record the readback and give the question, or the late-cancel line."""
    if not stays.free_to_cancel(conv, reservation):
        return late_cancel_line(conv, reservation)
    key = READBACK_PREFIX + reservation["id"]
    stays.readback_changes(conv, key, cancel_fields(conv, reservation))
    ask = stays.ask_yes_no(cancel_question_text(conv, reservation))
    return (
        f"{ask} It's free to cancel. On a yes or an 'okay', call cancel_reservation with "
        "caller_confirmed='true'.\n\n"
        + stays.call_state(
            conv,
            [
                "Task: cancel a reservation",
                f"Reservation: {stays.describe(conv, reservation)}",
            ],
            "Wait for the answer to cancelling it. A yes or an acknowledgement ('okay', 'sure') is a yes: "
            "call cancel_reservation with caller_confirmed='true'. A hedge or a question back: answer "
            "or wait, then call cancel_reservation with caller_confirmed='false' and ask the question "
            "it gives.",
        )
    )


@func_description(
    "Cancel the reservation, once the caller has said yes to cancelling it."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, cancelling that now.", 3), ("Just a moment.", 3)],
)
def cancel_reservation(conv: Conversation, flow: Flow, caller_confirmed: str):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "cancel_reservation")
    reservation = stays.selected(conv)
    if not reservation and conv.state.cancelled_text:
        return (
            f'Already cancelled; don\'t cancel again. Say: "{conv.state.cancelled_text}" Then ask '
            "if there's anything else."
        )
    if not reservation:
        return "First find out which reservation they want to cancel, then call choose_reservation."
    if not stays.free_to_cancel(conv, reservation):
        return late_cancel_line(conv, reservation)
    key = READBACK_PREFIX + reservation["id"]
    question = cancel_question_text(conv, reservation)
    if not stays.readback_is_current(conv, key, cancel_fields(conv, reservation)):
        return cancel_question(conv, reservation)
    if not stays.is_true(caller_confirmed):
        return stays.ask_again(question, ON_YES, "cancel_reservation")

    try:
        api_client.cancel_reservation(conv, reservation["id"])
    except Exception:
        conv.log.error("cancel_reservation failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't cancel that just now. Let me put you through to the front "
            "desk. One moment please.",
        )

    conv.write_metric("CANCEL_SUCCESSFUL")
    done = f"Your reservation for {stays.short_describe(conv, reservation)} is cancelled, at no charge."
    conv.state.cancelled_text = done
    conv.state.selected_reservation_id = ""
    stays.forget_readback(conv, key)
    conv.exit_flow()
    return (
        f'CANCELLED: no charge. Say: "{done}" Then ask if there\'s anything else; if they want '
        "a new stay, call start_booking."
    )
