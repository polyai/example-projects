from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.route_booking_phase import (
    _advance_booking_phase,
    _prepare_booking_context,
)
from functions import connector_flows
from functions.check_availability import _check_availability
from functions.cross_sell_utils import ask_for_site
from functions.result_helpers import unwrap_tool_result


@func_description(
    "Check after collecting date/time/party size; only its result establishes availability. Oversized parties enter inquiry."
)
@func_parameter("date", 'Requested YYYY-MM-DD; "-" if unknown.')
@func_parameter(
    "time",
    'Requested 24-hour HH:MM; "-" if unknown. A party-size change keeps the earlier time.',
)
@func_parameter("party_size", "Guest count.")
@func_parameter(
    "selected_table_type",
    'Requested standard/outdoor/high-top/bar/counter; "-" if unspecified.',
)
@func_parameter(
    "selected_experience_ids",
    "Requested IDs as JSON list, e.g. [123]; N/A=standard table.",
)
@func_parameter(
    "restaurant",
    'The restaurant or location the caller asked for, in their words, even one you don\'t know; "-" if they named none.',
)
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
    date: str,
    time: str,
    party_size: int,
    selected_table_type: str,
    selected_experience_ids: str,
    restaurant: str,
):
    _prepare_booking_context(conv)
    # A fresh lookup cannot reuse the prior hold or its write proposal.
    conv.state.res_token = None
    conv.state.restaurant_write_proposal = None
    if not_checked := ask_for_site(conv, restaurant):
        return not_checked
    result = _check_availability(
        conv, date, time, party_size, selected_table_type, selected_experience_ids
    )
    if (
        isinstance(result, dict)
        and result.get("type") not in {"normal", "error", "transfer"}
        and not any(key in result for key in ("handoff", "content"))
    ):
        conv.log.error(
            "Unexpected availability tool result", result_kind=type(result).__name__
        )
    if isinstance(result, dict):
        if result.get("outcome") == "large_party_required":
            if off := connector_flows.switched_off(conv, "large_party"):
                conv.exit_flow()
                return off
            conv.goto_flow("large_party")
        elif result.get("type") == "transfer":
            conv.exit_flow()
    if (
        isinstance(result, dict)
        and result.get("type") == "normal"
        and result.get("outcome") == "availability_found"
        and conv.state.get("availability_data")
    ):
        _advance_booking_phase(conv, flow)
    return unwrap_tool_result(result)
