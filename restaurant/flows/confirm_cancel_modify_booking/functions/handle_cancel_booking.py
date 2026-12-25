from _gen import *  # <AUTO GENERATED>
from functions.cancel_booking import _cancel_booking
from functions.confirm_cancel_modify_utils import (
    record_intent,
    resolve_booking,
    transfer_if_booking_locked,
)
from functions.cross_sell_utils import leave_booking
from functions.result_helpers import unwrap_tool_result
from functions.write_confirmation_utils import confirmation_gate, declined_line


@func_description(
    "Cancel an existing booking. Call handle_get_bookings first, then pass the ID of the booking they want cancelled."
)
@func_parameter("booking_id", "Reservation ID from handle_get_bookings")
@func_parameter(
    "caller_confirmed",
    "True only after the caller confirms cancellation of the current readback; otherwise false.",
)
@func_parameter(
    "caller_declined",
    "True only if the caller turned this tool's readback down (a no, or leave it); otherwise false.",
)
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=3,
    delay_responses=[
        ("$delay_control_booking_cancellation_1", 3),
        ("$delay_control_booking_cancellation_2", 3),
    ],
)
def handle_cancel_booking(
    conv: Conversation,
    flow: Flow,
    booking_id: str,
    caller_confirmed: bool,
    caller_declined: bool,
):
    result = record_intent(conv, "cancel") or transfer_if_booking_locked(
        conv, resolve_booking(conv, booking_id), "cancel"
    )
    if result is None:
        if declined := declined_line(conv, "cancel", caller_declined):
            return declined
        booking = resolve_booking(conv, booking_id)
        if booking:
            gate = confirmation_gate(
                conv,
                "cancel",
                {"variant": conv.variant_name, "booking": booking},
                caller_confirmed,
            )
            if gate:
                return gate
        result = _cancel_booking(conv, booking_id)
    if isinstance(result, dict):
        # `_cancel_booking` only returns a "normal" result once cancellation
        # succeeded — every other outcome is "error" or "transfer".
        if result.get("type") in {"normal", "transfer"}:
            conv.exit_flow()
        # Done with a booking found at a sister site: back to the restaurant the caller rang.
        if result.get("type") == "normal":
            leave_booking(conv)
    return unwrap_tool_result(result)
