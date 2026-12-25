from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.route_booking_phase import (
    _advance_booking_phase,
    _prepare_booking_context,
)
from functions.cross_sell_utils import take_sister_offer
from functions.result_helpers import unwrap_tool_result
from functions.select_booking_slot import _select_booking_slot


@func_description(
    "Hold a chosen available slot; this never completes booking, and the result says what to do next. Disclose returned payment requirements; retry only after agreement. No phone card collection."
)
@func_parameter("date", "Chosen YYYY-MM-DD.")
@func_parameter("time", "Chosen 24-hour HH:MM.")
@func_parameter("party_size", "Guest count.")
@func_parameter("experience_id", "Chosen availability experience ID; 0=standard.")
@func_parameter(
    "selected_table_type", "standard/outdoor/bar/high-top/counter; default standard."
)
@func_parameter(
    "payment_accepted",
    "Initially false; true only after explicit agreement to this tool's disclosed requirement.",
)
@func_parameter(
    "selected_dining_area",
    'The part of the restaurant the caller asked to sit in, in their words (e.g. "dining room", "lounge", "patio"), or "-" if they did not ask for one. Only an area the caller named, or agreed to when you offered it: a quality like "quiet", "by the window" or "a booth" is a booking note, not an area. Never swap in a different area they have not agreed to: if theirs has no table, this tool says so. An area is not a table type: leave selected_table_type as "standard" unless they also asked for a table type.',
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=4,
    delay_responses=[
        ("$just_a_second_utterance", 2),
        ("$delay_control_availability_2", 2),
        ("$just_a_second_utterance", 2),
        ("$delay_control_availability_2", 2),
    ],
)
def handle_select_booking_slot(
    conv: Conversation,
    flow: Flow,
    date: str,
    time: str,
    party_size: int,
    experience_id: int,
    selected_table_type: str,
    payment_accepted: bool,
    selected_dining_area: str,
):
    _prepare_booking_context(conv)
    take_sister_offer(conv)
    result = _select_booking_slot(
        conv,
        date,
        time,
        party_size,
        experience_id,
        selected_table_type,
        payment_accepted,
        selected_dining_area,
    )
    if isinstance(result, dict) and result.get("type") == "transfer":
        conv.exit_flow()
    if (
        isinstance(result, dict)
        and result.get("type") == "normal"
        and result.get("outcome") == "slot_locked"
        and conv.state.get("res_token")
    ):
        _advance_booking_phase(conv, flow)
    return unwrap_tool_result(result)
