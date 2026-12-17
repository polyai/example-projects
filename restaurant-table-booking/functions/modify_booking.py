import datetime as dt

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import (
    ErrorCode,
    Experience,
    ModifyBookingRequest,
    get_booking_service,
)
from functions.check_availability import (
    arm_modify_write,
    consume_and_revalidate_modify,
    modify_request_context,
)
from functions.config_utils import (
    get_max_party_size,
    get_restaurant_id,
    get_sms_enabled,
)
from functions.confirm_cancel_modify_utils import (
    experience_change_transfer_reason,
    experience_on_change,
    format_booking,
    resolve_booking,
)
from functions.result_helpers import (
    create_error_result,
    create_normal_result,
    create_transfer_result,
)
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import is_na
from functions.write_booking_metric import write_booking_metric
from functions.write_confirmation_utils import confirmation_gate


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the confirm_cancel_modify_booking flow — use {{ft:handle_modify_booking}} inside that flow instead."
)
def modify_booking(conv: Conversation):
    pass


def _confirmed_modify_booking(
    conv,
    booking_id,
    new_partysize,
    new_time,
    new_date,
    booking_notes,
    caller_confirmed,
    caller_declined=False,
):
    """Read the change back, and make it only on the caller's fresh yes to that readback.

    Returns the readback (or the gate's not-done line) as text, or a structured result:
    the change can't be checked, or _modify_booking's outcome. The tool unwraps it.
    """
    booking = resolve_booking(conv, booking_id)
    context, error = modify_request_context(
        conv, booking, new_partysize, new_time, new_date, booking_notes
    )
    if error:
        conv.state.restaurant_write_proposal = None
        return error
    gate = confirmation_gate(
        conv,
        "modify",
        {
            "variant": conv.variant_name,
            "booking": booking,
            "new_partysize": new_partysize,
            "new_time": new_time,
            "new_date": new_date,
            "notes": booking_notes,
            "availability": context,
        },
        caller_confirmed,
        caller_declined,
    )
    if gate:
        return gate
    arm_modify_write(conv, context)
    return _modify_booking(
        conv, booking_id, new_partysize, new_time, new_date, booking_notes
    )


def _modify_booking(conv, booking_id, new_partysize, new_time, new_date, booking_notes):
    booking = resolve_booking(conv, booking_id)
    if not booking:
        return create_error_result(
            "No booking with that ID is loaded. Call handle_get_bookings first, then handle_modify_booking with the booking ID from the lookup result."
        )
    conv.state.booking = booking
    if reason := experience_change_transfer_reason(conv, booking):
        return create_transfer_result(transfer_call(conv, reason))
    # Validate and convert party size
    new_partysize_int = None
    if new_partysize != "KEEP":
        try:
            new_partysize_int = int(new_partysize)
            # Strictly greater than, matching check_availability: a party of
            # exactly max_party_size can be booked, so it must be modifiable too.
            if new_partysize_int > get_max_party_size(conv):
                conv.state.requested_party_size = new_partysize_int
                return create_transfer_result(
                    transfer_call(conv, "restaurant_max_group_size")
                )
        except (ValueError, TypeError) as e:
            conv.log.warning(
                "Invalid party size in modify_booking",
                new_partysize=new_partysize,
                error=str(e),
            )
            return create_error_result(
                "Invalid party size provided. Please provide a valid number."
            )
    party_size = new_partysize_int or conv.state.booking.get("party_size")

    current_booking_datetime = dt.datetime.fromisoformat(
        conv.state.booking.get("date_time")
    )

    # Parse date
    parsed_date = None
    try:
        if not new_date or new_date == "KEEP":
            parsed_date = current_booking_datetime.date()
        else:
            parsed_date = dt.date.fromisoformat(new_date)
    except ValueError:
        pass
    if new_date != "KEEP" and not parsed_date:
        return create_error_result(
            "The date you provided was in the wrong format. If you know the date requested by the user, please try again using the following format: YYYY-MM-DD"
        )

    # Parse time
    parsed_time = None
    try:
        if not new_time or new_time == "KEEP":
            parsed_time = current_booking_datetime.time()
        else:
            parsed_time = dt.time.fromisoformat(new_time)
    except ValueError:
        pass
    if new_time != "KEEP" and not parsed_time:
        return create_error_result(
            "The time you provided was in the wrong format. If you know the time requested by the user, please try again using the following format: 11:00"
        )

    parsed_datetime = dt.datetime.combine(parsed_date, parsed_time)

    blocked = consume_and_revalidate_modify(
        conv, booking, new_partysize, new_time, new_date, booking_notes
    )
    if blocked:
        return blocked

    booking_service = get_booking_service(conv)

    # OpenTable replaces the notes with whatever the PUT carries, so "KEEP" must
    # resend the existing notes - sending None erased them on every change. A "-", "N/A" or
    # empty note keeps them too, so a placeholder can't wipe an allergy note.
    if booking_notes is None or booking_notes == "KEEP" or is_na(conv, booking_notes):
        notes_to_send = conv.state.booking.get("special_request")
    else:
        notes_to_send = booking_notes

    # The same experience the caller's yes covered (modify_request_context binds it).
    experience = experience_on_change(
        conv, booking, parsed_datetime.strftime("%Y-%m-%dT%H:%M"), party_size
    )
    request = ModifyBookingRequest(
        restaurant_id=get_restaurant_id(conv),
        booking_id=booking_id,
        original_datetime=current_booking_datetime,
        original_party_size=conv.state.booking.get("party_size"),
        new_datetime=parsed_datetime
        if (new_date != "KEEP" or new_time != "KEEP")
        else None,
        new_party_size=new_partysize_int,
        booking_notes=notes_to_send,
        experience=Experience(**experience) if experience else None,
    )

    response = booking_service.modify_booking(request)

    if not response.success:
        if response.error_code == ErrorCode.REDIRECT_TO_HOST:
            conv.log.warning(
                "Human intervention required", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(
                    conv,
                    "update_booking_requires_host",
                )
            )
        elif response.error_code == ErrorCode.MISSING_PARTY_SIZE:
            conv.log.warning("Invalid party size.", error_code=response.error_code)
            return create_error_result(
                "The party size is invalid. Ask about the number of people again."
            )
        elif response.error_code in {
            ErrorCode.INVALID_DATE_TIME,
            ErrorCode.DATE_TIME_IN_PAST,
            ErrorCode.RESTAURANT_CLOSED,
        }:
            conv.log.error("Invalid date or time", error_code=response.error_code)
            return create_error_result(
                "The date or time provided is invalid. Ask about the date and time again."
            )
        elif response.error_code == ErrorCode.INVALID_START_DATE_TIME:
            conv.log.warning("Invalid start date/time", error_code=response.error_code)
            return create_error_result(
                "You can only book slots which are 15 minutes after the current time at the restaurant. Ask about the date and time again."
            )
        elif response.error_code == ErrorCode.NO_AVAILABILITY and experience:
            # Some restaurants' experiences refuse every change this way, even to a time the
            # check has just offered, so asking for another time would loop.
            conv.log.warning("Experience change refused as unavailable")
            return create_transfer_result(
                transfer_call(conv, "update_experience_booking")
            )
        elif response.error_code == ErrorCode.NO_AVAILABILITY:
            # Taken between the recheck and the PUT; that check no longer holds.
            conv.log.warning(
                "New slot no longer available", error_code=response.error_code
            )
            conv.state.restaurant_modify_availability = None
            return create_error_result(
                "That time has just been taken, so the booking was not changed. Tell the caller, "
                "and ask whether another date or time would work. If they give one, call "
                "handle_check_availability for it."
            )
        elif response.error_code in {
            ErrorCode.INVALID_VERSION_OR_EXPERIENCE_ID,
            ErrorCode.MISSING_PARTY_SIZE_PER_PRICE_TYPE,
        }:
            conv.log.error(
                "Experience refused on a change", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(conv, "update_experience_booking")
            )
        elif response.error_code == ErrorCode.CANNOT_MODIFY_RESERVATION_IN_PAST:
            conv.log.error(
                "Cannot modify reservation in past", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(
                    conv,
                    "update_booking_in_past",
                )
            )
        else:
            conv.log.error(
                "Unhandled error during modification", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(
                    conv,
                    "update_booking_api_fail",
                )
            )

    # Write metrics
    write_booking_metric(conv, "AMEND_SUCCESSFUL", None, False)
    write_booking_metric(
        conv, "AMEND_SUCCESSFUL_DATE", parsed_datetime.strftime("%Y/%m/%d"), False
    )
    write_booking_metric(
        conv, "AMEND_SUCCESSFUL_TIME", parsed_datetime.strftime("%H:%M"), False
    )
    write_booking_metric(conv, "AMEND_SUCCESSFUL_COVERS", party_size, False)
    # The API's updated booking can be sparse (it never carries the deposit type), so start
    # from the booking as it was plus what was just changed, and let the response overwrite.
    # Otherwise a second change in the same call has no date or party size to work from.
    original_booking = conv.state.booking or {}
    had_deposit = original_booking.get("cancellation_type") == "Deposit"
    returned_booking = response.data.updated_booking if response.data else None
    updated_booking = {
        **original_booking,
        "date_time": parsed_datetime.strftime("%Y-%m-%dT%H:%M"),
        "party_size": party_size,
        "special_request": notes_to_send,
        **{
            key: value
            for key, value in (returned_booking or {}).items()
            if value is not None
        },
    }
    conv.state.booking = updated_booking
    # Kept in state: project-specific prompts read $formatted_bookings.
    conv.state.formatted_bookings = format_booking(conv, updated_booking)
    if experience:
        conv.log.info("Experience booking changed", experience_id=experience["id"])
    # Flow exit and routing should be handled by flow functions, not lower-level functions
    # Return success indicator so flow function can handle exit explicitly

    # Check if there are deposit implications (if original booking had deposit)
    deposit_note = ""
    if had_deposit:
        deposit_note = (
            " This booking has a deposit: tell the caller the "
            "change may affect their deposit amount and that they will receive a text with updated "
            "payment information. Do not ask for card details or payment."
        )

    if not get_sms_enabled(conv):
        deposit_note = (
            " This booking has a deposit and may require payment follow-up; do not promise a text or invent payment instructions."
            if had_deposit
            else ""
        )
    return create_normal_result(
        message=f"Confirm the booking has been updated, in one short sentence. Don't read the new details back again: the caller confirmed them just now.{deposit_note} Ask if there's anything else you can help with.",
    )
