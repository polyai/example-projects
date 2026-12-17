from _gen import *  # <AUTO GENERATED>
from functions import consultations
from functions.changes import cancel_question, reschedule_intro

MAX_UNCLEAR = 3  # answers to "which consultation?" that don't pick one before a message is offered


@func_description(
    "The caller has several upcoming consultations and means a different one from the one you asked about. Call it with their answer, even if it doesn't pick one out."
)
@func_parameter(
    "booking_date",
    "The date of the consultation they mean, as YYYY-MM-DD. Empty if not said.",
)
def choose_consultation(conv: Conversation, booking_date: str):
    picked = consultations.choose(conv, booking_date)
    if not picked:
        unclear = int(conv.state.booking_choice_unclear or 0) + 1
        conv.state.booking_choice_unclear = unclear
        if unclear >= MAX_UNCLEAR or not consultations.upcoming(conv):
            return (
                "Say you're sorry for the trouble and offer to take a message for the team "
                "(call start_message if they want one)."
            )
        listing = "; ".join(
            f"{consultations.describe(conv, b)} ({b['date']})"
            for b in consultations.upcoming(conv)
        )
        return (
            f"NOT CHOSEN (attempt {unclear} of {MAX_UNCLEAR}): ask which one they mean: {listing}. "
            "Then call choose_consultation again with whatever they say."
        )
    conv.state.booking_choice_unclear = 0
    if conv.current_flow == "cancel_consultation":
        return cancel_question(conv, picked)
    return reschedule_intro(conv, picked)
