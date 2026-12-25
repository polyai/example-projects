from _gen import *  # <AUTO GENERATED>
from functions.get_bookings import _get_bookings
from functions.result_helpers import unwrap_tool_result


@func_description(
    "Look up existing bookings. Call this after collect_phone_number, when the user wants to confirm, cancel, or modify a reservation. Do not invent booking details."
)
@func_parameter("intent", '"confirm", "cancel", or "modify"')
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=4,
    delay_responses=[
        ("$delay_control_cca_okay", 1),
        ("$delay_control_cca_lookup_1", 3),
        ("$delay_control_availability_2", 3),
        ("$delay_control_availability_3", 3),
    ],
)
def handle_get_bookings(conv: Conversation, flow: Flow, intent: str):
    result = _get_bookings(conv, intent)
    if isinstance(result, dict) and result.get("type") == "transfer":
        conv.exit_flow()
    return unwrap_tool_result(result)
