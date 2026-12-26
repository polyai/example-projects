from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.collect_phone_number import collect_phone_number
from functions.finalize_booking import _finalize_booking
from functions.make_booking_utils import apply_late_dining_area
from functions.phone_confirmation_utils import differs_from_saved_contact
from functions.result_helpers import unwrap_tool_result
from functions.write_confirmation_utils import confirmation_gate, confirmed


# The fillers are also the deadline: 18s covers the booking request's timeout plus the LLM
# call that words a failure's handoff line. The repeats only play on a slow booking.
@func_description(
    "Finalize only after held slot, saved name and saved phone. Only success completes booking."
)
@func_parameter("booking_notes", 'All special requests combined; "-" if none.')
@func_parameter(
    "dietary_requirements",
    "true if mentioned (include in notes); otherwise false. Do not ask unprompted.",
)
@func_parameter(
    "caller_confirmed", "false until caller confirms exact current readback; then true."
)
@func_parameter(
    "caller_declined",
    "True only if the caller turned this tool's readback down (a no, or leave it); otherwise false.",
)
@func_parameter(
    "selected_dining_area",
    'The part of the restaurant the caller asked to sit in at any point in the conversation, in their words (e.g. "dining room", "lounge", "patio"), or "-" if they did not ask for one. Only an area the caller named, or agreed to when you offered it: a quality like "quiet", "by the window" or "a booth" is a booking note, not an area. Never swap in a different area they have not agreed to: if theirs has no table, this tool says so.',
)
@func_parameter(
    "phone_number",
    'The contact number for this booking as the caller last gave or corrected it, as digits; "-" if they gave none.',
)
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=2,
    delay_responses=[
        ("$delay_control_finalise_1", 3),
        ("$delay_control_finalise_2", 2),
        ("$delay_control_finalise_1", 3),
        ("$delay_control_finalise_2", 2),
    ],
)
def handle_finalize_booking(
    conv: Conversation,
    flow: Flow,
    booking_notes: str,
    dietary_requirements: bool,
    caller_confirmed: bool,
    caller_declined: bool,
    selected_dining_area: str,
    phone_number: str,
):
    if differs_from_saved_contact(conv, phone_number):
        # A number corrected after it was saved is read back and saved before anything is booked,
        # and the booking question is asked again.
        conv.state.restaurant_write_proposal = None
        flow.goto_step("Collect Booking Contact")
        return collect_phone_number(conv, flow, phone_number, False, False)
    # A dining area asked for after the slot was held: hold it there before the readback, so
    # the caller confirms the new hold. A new token needs a new readback.
    if late_area := apply_late_dining_area(conv, selected_dining_area):
        # The table picked first is still held, and the caller is still choosing.
        conv.state.held_slot_dropped = False
        area_message, back_to_availability = late_area
        if back_to_availability:
            # The caller picks again, and handle_select_booking_slot is a Choose Booking Slot tool.
            flow.goto_step("Choose Booking Slot")
        return area_message
    details = {
        key: conv.state.get(key)
        for key in (
            "requested_datetime",
            "requested_party_size",
            "party_size",
            "table_type",
            "selected_experience",
            "first_name_spelling",
            "last_name_spelling",
            "phone_number",
            "country_code",
            "res_token",
            "dining_area_name",
        )
    }
    details.update(
        variant=conv.variant_name,
        notes=booking_notes,
        dietary_requirements=dietary_requirements,
    )
    gate = confirmation_gate(conv, "create", details, caller_confirmed, caller_declined)
    if gate:
        # Only a no to this readback drops the table: a missing detail still has to be given.
        conv.state.held_slot_dropped = confirmed(
            caller_declined
        ) and not conv.state.get("restaurant_write_proposal")
        return gate
    result = _finalize_booking(conv, booking_notes, dietary_requirements)
    if isinstance(result, dict):
        # `finalize_booking` only returns a "normal" result once the booking
        # succeeded — every other outcome is "error" or "transfer".
        if result.get("type") in {"normal", "transfer"}:
            conv.exit_flow()
        # An error with no reason asks for a detail again, and the table is still theirs.
        conv.state.held_slot_dropped = result.get("type") != "error" or bool(
            result.get("reason")
        )
    return unwrap_tool_result(result)
