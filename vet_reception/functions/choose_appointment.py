from _gen import *  # <AUTO GENERATED>
from functions import appointments

MAX_UNCLEAR = (
    3  # answers to "which appointment?" that don't pick one before a message is offered
)


@func_description(
    "The caller has several upcoming appointments and means a different one from the one you asked about. Call it with their answer, even if it doesn't pick one out."
)
@func_parameter(
    "appointment_date",
    "The date of the appointment they mean, as YYYY-MM-DD. Empty if not said.",
)
def choose_appointment(conv: Conversation, appointment_date: str):
    picked = appointments.choose(conv, appointment_date)
    if not picked:
        unclear = int(conv.state.appointment_choice_unclear or 0) + 1
        conv.state.appointment_choice_unclear = unclear
        if unclear >= MAX_UNCLEAR or not appointments.upcoming(conv):
            return (
                "Say you're sorry for the trouble and offer to take a message for the clinic team "
                "(call start_message if they want one)."
            )
        listing = "; ".join(
            f"{appointments.describe(conv, a)} ({a['date']})"
            for a in appointments.upcoming(conv)
        )
        return (
            f"NOT CHOSEN (attempt {unclear} of {MAX_UNCLEAR}): ask which one they mean: {listing}. "
            "Then call choose_appointment again with whatever they say."
        )
    conv.state.appointment_choice_unclear = 0
    if conv.current_flow == "cancel_appointment":
        from flows.cancel_appointment.functions.cancel_appointment import (
            cancel_question,
        )

        return cancel_question(conv, picked)
    from flows.reschedule_appointment.functions.find_new_time import reschedule_intro

    return reschedule_intro(conv, picked)
