from _gen import *  # <AUTO GENERATED>
from functions.check_availability import (
    _check_availability,
    _modify_seating,
    begin_modify_availability,
)
from functions.confirm_cancel_modify_utils import (
    experience_change_transfer_reason,
    get_booking_experience,
    record_intent,
    resolve_booking,
    transfer_if_booking_locked,
)
from functions.result_helpers import (
    create_error_result,
    create_transfer_result,
    unwrap_tool_result,
)
from functions.transfer_call import _transfer_required as transfer_call


@func_description(
    "Check availability for a new date/time before modifying a booking to it. Do not tell the user a table is free without calling this."
)
@func_parameter(
    "booking_id",
    "Reservation ID of the booking being changed, from handle_get_bookings",
)
@func_parameter("date", "Requested new date as YYYY-MM-DD")
@func_parameter("time", "Requested new time as 24-hour HH:MM (e.g. 19:00)")
@func_parameter("party_size", "Number of guests")
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=7,
    delay_responses=[
        ("$delay_control_availability_1", 3),
        ("$delay_control_availability_2", 2),
        ("$delay_control_availability_3", 3),
    ],
)
def handle_check_availability(
    conv: Conversation,
    flow: Flow,
    booking_id: str,
    date: str,
    time: str,
    party_size: int,
):
    # Checking a new slot in this flow is always for a change. Record it, so a
    # caller who looked the booking up to confirm it is not treated as making a
    # new booking.
    conv.state.restaurant_modify_availability = None
    conv.state.restaurant_modify_write_authorization = None
    conv.state.restaurant_write_proposal = None
    result = record_intent(conv, "modify")
    if result is None:
        result = _select_booking_to_change(conv, booking_id)
    if result is None:
        context, result = begin_modify_availability(
            conv, resolve_booking(conv, booking_id)
        )
    if result is None:
        booking = resolve_booking(conv, booking_id)
        # An experience booking that got this far is one the agent changes: it's checked for
        # its own experience whatever the seating, since the change keeps the experience. Any
        # other booking keeps its seating.
        experience = get_booking_experience(conv, booking)
        experience_id = int(experience["experience_id"]) if experience else None
        result = _check_availability(
            conv,
            date,
            time,
            party_size,
            "-" if experience_id else _modify_seating(booking),
            {experience_id} if experience_id else "N/A",
            keep_site=True,
            modify_context=context,
        )
    if isinstance(result, dict) and result.get("type") == "transfer":
        conv.exit_flow()
    result = unwrap_tool_result(result)
    if (
        isinstance(result, str)
        and "✓ The requested time" in result
        and "but only for" not in result
    ):
        # Its readback is the confirmation question; asking first makes the caller say yes twice.
        result += (
            "\nThe requested change is available: call handle_modify_booking now with "
            "caller_confirmed=false and say its readback. Do not ask your own confirmation first."
        )
    return result


def _select_booking_to_change(conv, booking_id):
    """Select the booking the caller picked, then apply the locked-booking and experience
    checks to it. Returns a result to stop on, else None.

    With several bookings found the lookup selects none, so the ID is what says which one.
    """
    booking = resolve_booking(conv, booking_id)
    if booking is None:
        return create_error_result(
            "Select a reservation ID from the current booking lookup first."
        )
    conv.state.booking = booking
    locked = transfer_if_booking_locked(conv, booking, "modify")
    if locked is not None:
        return locked
    if reason := experience_change_transfer_reason(conv, booking):
        return create_transfer_result(transfer_call(conv, reason))
    return None
