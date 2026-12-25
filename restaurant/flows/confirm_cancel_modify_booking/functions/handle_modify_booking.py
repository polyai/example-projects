import math

from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_max_party_size
from functions.confirm_cancel_modify_utils import (
    experience_change_transfer_reason,
    record_intent,
    resolve_booking,
    transfer_if_booking_locked,
)
from functions.cross_sell_utils import leave_booking
from functions.modify_booking import _confirmed_modify_booking, _modify_booking
from functions.result_helpers import unwrap_tool_result


@func_description(
    'Change date, time, party size, or notes on an existing booking. Call handle_get_bookings first. If date, time or party size is changing, call handle_check_availability for the new slot before this. Use "KEEP" for every field that is not changing. Cannot change name, email, phone, or experience.'
)
@func_parameter("booking_id", "Reservation ID from handle_get_bookings")
@func_parameter("new_partysize", 'Updated number of guests, or "KEEP" if not changing')
@func_parameter(
    "new_time", 'Updated time as 24-hour HH:MM (e.g. 18:00), or "KEEP" if not changing'
)
@func_parameter("new_date", 'Updated date as YYYY-MM-DD, or "KEEP" if not changing')
@func_parameter(
    "booking_notes",
    'All notes the booking should have after the change, in one string: this replaces its existing special requests, so include any that still apply. "KEEP" if not changing',
)
@func_parameter(
    "caller_confirmed",
    "True only after the caller confirms the exact changed reservation readback; otherwise false.",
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
def handle_modify_booking(
    conv: Conversation,
    flow: Flow,
    booking_id: str,
    new_partysize: str,
    new_time: str,
    new_date: str,
    booking_notes: str,
    caller_confirmed: bool,
    caller_declined: bool,
):
    result = record_intent(conv, "modify") or transfer_if_booking_locked(
        conv, resolve_booking(conv, booking_id), "modify"
    )
    if result is None:
        booking = resolve_booking(conv, booking_id)
        size = _party_size_or_keep(new_partysize)

        # An experience booking the agent can't change goes to the restaurant team.
        domain_route = bool(experience_change_transfer_reason(conv, booking))
        if type(size) is int and size > get_max_party_size(conv):
            domain_route = True
        if domain_route:
            # These implementation branches return the existing required human route
            # before any write; they do not need a new-slot availability receipt.
            result = _modify_booking(
                conv, booking_id, size, new_time, new_date, booking_notes
            )
        else:
            result = _confirmed_modify_booking(
                conv,
                booking_id,
                size,
                new_time,
                new_date,
                booking_notes,
                caller_confirmed,
                caller_declined,
            )
    if isinstance(result, dict):
        # `_modify_booking` only returns a "normal" result once the update
        # succeeded — every other outcome is "error" or "transfer".
        if result.get("type") in {"normal", "transfer"}:
            conv.exit_flow()
        # Done with a booking found at a sister site: back to the restaurant the caller rang.
        if result.get("type") == "normal":
            leave_booking(conv)
    return unwrap_tool_result(result)


def _party_size_or_keep(value):
    """Return "KEEP", or the number of guests as an int.

    new_partysize is a string parameter so "KEEP" fits its schema, so the size can arrive as
    "4" or "4.0". Anything else ("4.5", "inf", "four") goes on as a string for _modify_booking
    to reject, rather than being rounded to a different size.
    """
    if isinstance(value, str) and value.strip().upper() == "KEEP":
        return "KEEP"
    try:
        number = float(value)
    except TypeError, ValueError:
        return value
    if math.isfinite(number) and number.is_integer():
        return int(number)
    return str(value)
