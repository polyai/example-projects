from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.route_booking_phase import (
    _advance_booking_phase,
    _prepare_booking_context,
)
from functions.result_helpers import unwrap_tool_result
from functions.select_experience_prices import _select_experience_prices


@func_description("Record price-option counts only when slot selection requested them.")
@func_parameter(
    "prices_list",
    'JSON [{"price_id":id,"count":n}]; offered IDs only; counts sum to party size.',
)
def handle_select_experience_prices(conv: Conversation, flow: Flow, prices_list: str):
    _prepare_booking_context(conv)
    result = _select_experience_prices(conv, prices_list)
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
