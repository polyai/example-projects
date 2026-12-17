from _gen import *  # <AUTO GENERATED>
from functions import bookings

MAX_UNCLEAR = (
    3  # answers to "which booking?" that don't pick one before a message is offered
)


@func_description(
    "The caller has several upcoming bookings and means a different one from the one you asked about. Call it with their answer, even if it doesn't pick one out."
)
@func_parameter(
    "booking_date",
    "The date of the booking they mean, as YYYY-MM-DD. Empty if not said.",
)
def choose_booking(conv: Conversation, booking_date: str):
    picked = bookings.choose(conv, booking_date)
    if not picked:
        unclear = int(conv.state.booking_choice_unclear or 0) + 1
        conv.state.booking_choice_unclear = unclear
        if unclear >= MAX_UNCLEAR or not bookings.upcoming(conv):
            return (
                "Say you're sorry for the trouble and offer to take a message for the manager "
                "(call start_message if they want one)."
            )
        listing = "; ".join(
            f"{bookings.describe(conv, b)} ({b['date']})"
            for b in bookings.upcoming(conv)
        )
        return (
            f"NOT CHOSEN (attempt {unclear} of {MAX_UNCLEAR}): ask which one they mean: {listing}. "
            "Then call choose_booking again with whatever they say."
        )
    conv.state.booking_choice_unclear = 0
    if conv.current_flow == "cancel_booking":
        from flows.cancel_booking.functions.cancel_booking import cancel_question

        return cancel_question(conv, picked)
    from flows.move_booking.functions.find_new_time import move_intro

    return move_intro(conv, picked)
