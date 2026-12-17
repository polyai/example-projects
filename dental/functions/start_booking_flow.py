from _gen import *  # <AUTO GENERATED>
from functions import appointments


@func_description(
    "The caller wants a new appointment (to see the dentist, a toothache visit, a treatment visit, a check-up and cleaning). Call it as soon as an explicit appointment request is clear, even if they are also giving details. A question about whether we offer a named service isn't a booking request: answer it first. Being able to book doesn't mean we offer a service or take walk-ins. Not for a new patient (never seen here): the team books new patients, so hand the call off."
)
def start_booking_flow(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "BOOK_APPOINTMENT")
    # A read-back left unanswered on an earlier visit to a task needs asking again.
    appointments.invalidate_proposal(conv)
    conv.state.booking_request = None
    conv.state.booked_appointment_id = ""
    appointments.forget_readback(conv, "booking")
    gate = appointments.gate(conv, "book_appointment")
    if gate:
        return gate
    conv.goto_flow("book_appointment")
    return "BOOKING: the caller is verified. Carry on with the booking."
