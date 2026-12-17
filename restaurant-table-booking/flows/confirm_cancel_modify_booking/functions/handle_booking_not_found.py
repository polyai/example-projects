from _gen import *  # <AUTO GENERATED>
from functions.booking_not_found import _booking_not_found
from functions.result_helpers import unwrap_tool_result


@func_description(
    "Call after handle_get_bookings if none of the results match the date or time the user described."
)
@func_parameter(
    "booking_date",
    'Date they described as YYYY-MM-DD, or "-" if they did not give a date',
)
@func_parameter(
    "booking_time", 'Time they described as HH:MM, or "-" if they did not give a time'
)
def handle_booking_not_found(
    conv: Conversation, flow: Flow, booking_date: str, booking_time: str
):
    result = _booking_not_found(conv, booking_date, booking_time)
    if isinstance(result, dict) and result.get("type") == "transfer":
        conv.exit_flow()
    return unwrap_tool_result(result)
