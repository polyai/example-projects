from _gen import *  # <AUTO GENERATED>
from functions import stays

MAX_UNCLEAR = (
    3  # answers to "which reservation?" that don't pick one before a message is offered
)


def reservation_details(conv, reservation: dict) -> str:
    """Everything the caller may ask about one reservation, for the Check Reservation step."""
    rates, total = stays.reservation_total(conv, reservation)
    if stays.free_to_cancel(conv, reservation):
        cancel = f"Free cancellation until {stays.say_deadline(conv, reservation)}."
    else:
        cancel = (
            f"The free cancellation deadline, {stays.say_deadline(conv, reservation)}, has "
            f"passed: {stays.late_cancel_cost(conv, rates[0])}."
        )
    lines = [
        "Task: check a reservation",
        f"Reservation: {stays.describe(conv, reservation)}",
        f"Total: ${total} before taxes",
        cancel,
    ]
    return stays.call_state(
        conv,
        lines,
        "Tell the caller what they asked about from this, briefly. To cancel, call start_cancel.",
    )


@func_description(
    "The caller has several upcoming reservations and means a different one from the one you asked about. Call it with their answer, even if it doesn't pick one out."
)
@func_parameter(
    "arrival_date",
    "The arrival date of the reservation they mean, as YYYY-MM-DD. Empty if not said.",
)
def choose_reservation(conv: Conversation, arrival_date: str):
    picked = stays.choose(conv, arrival_date)
    if not picked:
        unclear = int(conv.state.reservation_choice_unclear or 0) + 1
        conv.state.reservation_choice_unclear = unclear
        if unclear >= MAX_UNCLEAR or not stays.upcoming(conv):
            return (
                "Say you're sorry for the trouble and offer to take a message for the front desk "
                "(call start_message if they want one)."
            )
        listing = "; ".join(
            f"{stays.describe(conv, r)} ({r['arrival']})" for r in stays.upcoming(conv)
        )
        return (
            f"NOT CHOSEN (attempt {unclear} of {MAX_UNCLEAR}): ask which one they mean: {listing}. "
            "Then call choose_reservation again with whatever they say."
        )
    conv.state.reservation_choice_unclear = 0
    if conv.current_flow == "cancel_reservation":
        from flows.cancel_reservation.functions.cancel_reservation import (
            cancel_question,
        )

        return cancel_question(conv, picked)
    return reservation_details(conv, picked)
