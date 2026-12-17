from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_amend_booking_enabled
from functions.confirm_cancel_modify_utils import (
    experience_change_transfer_reason,
    transfer_if_booking_locked,
)
from functions.modify_booking import _confirmed_modify_booking, _modify_booking
from functions.result_helpers import create_transfer_result, unwrap_tool_result
from functions.transfer_call import _transfer_required as transfer_call


@func_description(
    "Add notes to a booking completed on this call; other bookings require start_confirm_cancel_modify_booking."
)
@func_parameter(
    "combined_booking_notes", "All notes, including before and after finalization."
)
@func_parameter(
    "caller_confirmed",
    "True only after the caller confirms the exact notes readback; otherwise false.",
)
@func_parameter(
    "caller_declined",
    "True only if the caller turned this tool's readback down (a no, or leave it); otherwise false.",
)
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=3,
    delay_responses=[
        ("$delay_control_modify_booking_1", 2),
        ("$delay_control_modify_booking_2", 1),
        ("$delay_control_availability_2", 2),
    ],
)
def add_notes_after_finalizing_booking(
    conv: Conversation,
    combined_booking_notes: str,
    caller_confirmed: bool,
    caller_declined: bool,
):
    booking = conv.state.booking
    if not booking:
        return (
            "No booking was made on this call. Call start_confirm_cancel_modify_booking "
            "to look up the booking and add the notes there."
        )
    booking_id = booking.get("reservation_id")
    # The site's amendment switch and the restaurant's lock apply to notes as to any change.
    # Not record_intent: its cca_intent "modify" would make a later new booking an amendment.
    if not get_amend_booking_enabled(conv):
        return unwrap_tool_result(
            create_transfer_result(transfer_call(conv, "amend_booking_disabled"))
        )
    if locked := transfer_if_booking_locked(conv, booking, "modify"):
        return unwrap_tool_result(locked)
    if experience_change_transfer_reason(conv, booking):
        # Goes to the restaurant before any readback, as in handle_modify_booking.
        return unwrap_tool_result(
            _modify_booking(
                conv, booking_id, "KEEP", "KEEP", "KEEP", combined_booking_notes
            )
        )
    return unwrap_tool_result(
        _confirmed_modify_booking(
            conv,
            booking_id,
            "KEEP",
            "KEEP",
            "KEEP",
            combined_booking_notes,
            caller_confirmed,
            caller_declined,
        )
    )
