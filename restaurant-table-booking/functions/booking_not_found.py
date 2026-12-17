from datetime import date, datetime, time

from _gen import *  # <AUTO GENERATED>
from functions.confirm_cancel_modify_utils import format_bookings
from functions.result_helpers import (
    create_normal_result,
    create_transfer_result,
)
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import is_na


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the confirm_cancel_modify_booking flow — use {{ft:handle_booking_not_found}} inside that flow instead."
)
def booking_not_found(conv: Conversation):
    pass


def _booking_not_found(conv, booking_date, booking_time):
    # state.bookings is always a dict
    filtered_bookings = (
        list(conv.state.bookings.values()) if conv.state.bookings else []
    )

    if not is_na(conv, booking_date):
        filtered_bookings = [
            booking
            for booking in filtered_bookings
            if datetime.fromisoformat(booking.get("date_time")).date()
            == date.fromisoformat(booking_date)
        ]
    if not is_na(conv, booking_time):
        filtered_bookings = [
            booking
            for booking in filtered_bookings
            if datetime.fromisoformat(booking.get("date_time")).time()
            == time.fromisoformat(booking_time)
        ]
    if filtered_bookings:
        formatted_bookings = format_bookings(conv, filtered_bookings)
        return create_normal_result(
            f"This information seems to match these bookings:\n {formatted_bookings}."
        )
    return create_transfer_result(
        transfer_call(
            conv,
            "booking_not_found",
        )
    )
