from _gen import *  # <AUTO GENERATED>
from functions.booking_service import (
    CancelBookingRequest,
    ErrorCode,
    get_booking_service,
)
from functions.config_utils import get_restaurant_id
from functions.confirm_cancel_modify_utils import resolve_booking
from functions.result_helpers import (
    create_error_result,
    create_normal_result,
    create_transfer_result,
)
from functions.transfer_call import _transfer_required as transfer_call
from functions.write_booking_metric import write_booking_metric


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the confirm_cancel_modify_booking flow — use {{ft:handle_cancel_booking}} inside that flow instead."
)
def cancel_booking(conv: Conversation):
    pass


def _cancel_booking(conv, booking_id):
    booking = resolve_booking(conv, booking_id)
    if not booking:
        return create_error_result(
            "No booking with that ID is loaded. Call handle_get_bookings first, then handle_cancel_booking with the booking ID from the lookup result."
        )

    # Experience bookings are cancelled like any other: OpenTable applies the
    # experience's refund or charge, and refuses with RedirectToHost when it can't.
    booking_service = get_booking_service(conv)

    request = CancelBookingRequest(
        restaurant_id=get_restaurant_id(conv), booking_id=booking_id
    )

    response = booking_service.cancel_booking(request)

    if not response.success:
        if response.error_code == ErrorCode.REDIRECT_TO_HOST:
            conv.log.warning(
                "Human intervention required", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(
                    conv,
                    "cancel_booking_requires_host",
                )
            )
        else:
            conv.log.error(
                "Unhandled error during cancellation", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(
                    conv,
                    "cancel_booking_api_fail",
                )
            )

    # metrics writing
    write_booking_metric(conv, "CANCEL_SUCCESSFUL", None, False)

    # Flow exit and routing should be handled by flow functions, not lower-level functions
    # Return success indicator so flow function can handle exit explicitly

    return create_normal_result(
        message="Confirm the booking has been cancelled, in one short sentence without repeating its details. Ask if there's anything else you can help with.",
    )
