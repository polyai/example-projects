from datetime import datetime

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import (
    Customer,
    ErrorCode,
    Experience,
    MakeBookingRequest,
    get_booking_service,
)
from functions.config_utils import (
    get_restaurant_id,
    get_sms_enabled,
    get_timezone,
    is_write_enabled,
)
from functions.cross_sell_utils import site_display_name
from functions.make_booking_utils import _payment_followup_unavailable
from functions.phone_confirmation_utils import needs_mobile, trusted_contact
from functions.result_helpers import (
    create_error_result,
    create_normal_result,
    create_transfer_result,
)
from functions.send_sms import unsent_sms_reminder
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import (
    PAYMENT_POLICIES,
    is_na,
    is_valid_potential_mobile_number,
    spoken_amount,
    spoken_policy_amount,
    spoken_table_type,
)
from functions.write_booking_metric import write_booking_metric


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the make_booking flow — use {{ft:handle_finalize_booking}} inside that flow instead."
)
def finalize_booking(conv: Conversation):
    pass


def _finalize_booking(conv, booking_notes, dietary_requirements):
    booking_service = get_booking_service(conv)

    # Name and phone number are collected and validated beforehand by
    # {{ft:customer_name_given}} and {{ft:collect_phone_number}} — this only
    # guards against being called out of order.
    if not conv.state.get("first_name_spelling") or not conv.state.get(
        "last_name_spelling"
    ):
        return create_error_result(
            "The customer's name has not been collected yet. Call customer_name_given first."
        )
    # conv.state.phone_number is pre-seeded from the caller's own number at
    # call start (see start_function.py) and is therefore always truthy —
    # checking it alone would never catch a skipped collect_phone_number
    # call. country_code is only ever set by a successful
    # validate_and_save_phone_number call, so it doubles as the "was a
    # number actually collected and validated" signal.
    if not conv.state.get("phone_number") or not conv.state.get("country_code"):
        return create_error_result(
            "DO NOT proceed and DO NOT apologise to the user yet. A phone number has not "
            "been collected and validated for this booking. You MUST call collect_phone_number "
            "now, then call handle_finalize_booking again."
        )

    if trusted_contact(conv) is None:
        return create_error_result(
            "Collect and confirm the new booking contact before finalizing. Do not read a caller-ID or lookup number."
        )

    if (
        is_write_enabled(conv)
        and conv.state.get("cancellation_type") in PAYMENT_POLICIES
        and not get_sms_enabled(conv)
    ):
        return _payment_followup_unavailable(conv, conv.state.get("cancellation_type"))

    # Build experience if selected
    experience = None
    if conv.state.selected_experience:
        experience = Experience(
            id=conv.state.selected_experience["experience_id"],
            version=conv.state.selected_experience["version"],
            party_size_per_price_type=conv.state.party_size_per_price_type,
        )

    try:
        phone_number_int = int(conv.state.phone_number.removeprefix("0"))
        country_code_int = int(conv.state.country_code)
    except (ValueError, TypeError, AttributeError) as e:
        conv.log.error(
            "Invalid phone number or country code during finalize_booking",
            error_class=type(e).__name__,
        )
        return create_error_result(
            "DO NOT proceed and DO NOT apologise to the user yet. The stored phone number or "
            "country code is invalid. You MUST call collect_phone_number now with the number "
            "the user gives you, then call handle_finalize_booking again."
        )

    # A number saved before the slot's card hold or payment was known is held to it here.
    if needs_mobile(conv, "booking") and not is_valid_potential_mobile_number(
        country_code_int, str(phone_number_int)
    ):
        return create_error_result(
            "DO NOT proceed and DO NOT apologise to the user yet. This slot's card hold or "
            "payment needs a mobile number, and the saved number is not one. You MUST call "
            "collect_phone_number now, then call handle_finalize_booking again."
        )

    customer = Customer(
        first_name=conv.state.first_name_spelling,
        last_name=conv.state.last_name_spelling,
        phone_number=phone_number_int,
        country_code=country_code_int,
    )

    reservation_token = conv.state.get("res_token")
    if (
        not reservation_token
        or not isinstance(reservation_token, str)
        or not reservation_token.strip()
    ):
        conv.log.error(
            "Missing or invalid reservation_token during finalize_booking",
            res_token_value=reservation_token,
        )
        return create_error_result(
            "No slot has been reserved yet. Call handle_check_availability, then handle_select_booking_slot for the chosen time, then handle_finalize_booking."
        )

    request = MakeBookingRequest(
        restaurant_id=get_restaurant_id(conv),
        reservation_token=reservation_token.strip(),
        customer=customer,
        experience=experience,
        booking_notes=booking_notes if not is_na(conv, booking_notes) else None,
        sms_notifications_enabled=get_sms_enabled(conv),
        table_type=conv.state.table_type,
        dining_area_id=(
            int(conv.state["dining_area_id"])
            if conv.state.get("dining_area_id")
            else None
        ),
    )

    response = booking_service.make_booking(request)

    if not response.success:
        if response.error_code == ErrorCode.MISSING_FIRST_NAME:
            conv.log.error("First name is missing", error_code=response.error_code)
            return create_error_result(
                "The user's first name is required. Ask for the first name again."
            )
        elif response.error_code == ErrorCode.MISSING_LAST_NAME:
            conv.log.error("Last name is missing", error_code=response.error_code)
            return create_error_result(
                "The user's last name is required. Ask for the last name again."
            )
        elif response.error_code == ErrorCode.ILLEGAL_PHONE_NUMBER:
            conv.log.error("Invalid phone number", error_code=response.error_code)
            if conv.state.invalid_phone_number:
                return create_transfer_result(
                    transfer_call(
                        conv,
                        "make_booking_api_fail",
                    )
                )
            conv.state.invalid_phone_number = True
            return create_error_result(
                "The phone number provided is invalid. Ask for a different mobile number and call collect_phone_number again, then handle_finalize_booking."
            )
        elif response.error_code == ErrorCode.INVALID_START_DATE_TIME:
            conv.log.error("Invalid start date/time", error_code=response.error_code)
            return create_transfer_result(
                transfer_call(
                    conv,
                    "make_booking_in_the_past",
                )
            )
        elif response.error_code == ErrorCode.NOT_SCC_ENABLED:
            conv.log.error(
                "Restaurant is not SCC enabled", error_code=response.error_code
            )
            return create_error_result(
                "This restaurant cannot process payments or credit card holds. Inform the user that bookings are not possible at this time.",
                reason="not_scc_enabled",
            )
        elif response.error_code == ErrorCode.NO_AVAILABILITY:
            conv.log.error(
                "Slot taken between lock and finalize", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(
                    conv,
                    "slot_taken_at_finalize",
                )
            )
        else:
            conv.log.error(
                "Unhandled error during booking", error_code=response.error_code
            )
            return create_transfer_result(
                transfer_call(
                    conv,
                    "make_booking_api_fail",
                )
            )

    # Handle successful booking
    booking = response.data.booking if response.data else {}
    conv.state.booking = booking
    party_size = booking.get("party_size")
    date_time = datetime.fromisoformat(booking.get("date_time"))
    if date_time.tzinfo is not None:
        date_time = date_time.astimezone(get_timezone(conv))
    date = date_time.date()
    time = date_time.time()

    # Write metrics
    if conv.state.had_successful_booking:
        write_booking_metric(conv, "BOOKING_SUCCESSFUL_MULTIPLE", None, True)
    else:
        write_booking_metric(conv, "BOOKING_SUCCESSFUL", None, True)
    write_booking_metric(
        conv, "BOOKING_SUCCESSFUL_DATE", date.strftime("%Y/%m/%d"), False
    )
    write_booking_metric(conv, "BOOKING_SUCCESSFUL_TIME", time.strftime("%H:%M"), False)
    write_booking_metric(conv, "BOOKING_SUCCESSFUL_COVERS", party_size, False)
    write_booking_metric(
        conv,
        "BOOKING_SUCCESSFUL_CANCELLATION_POLICY",
        conv.state.cancellation_type.upper()
        if conv.state.cancellation_type
        else "NONE",
        False,
    )
    if experience:
        conv.write_metric(
            "BOOKED_EXPERIENCE_NAME",
            value=conv.state.selected_experience_name,
            write_once=True,
        )
    # Cross-sell: booking completed at a different site than originally called
    if (
        conv.state.get("cross_sell_original_variant")
        and conv.variant_name != conv.state.cross_sell_original_variant
    ):
        conv.write_metric("CROSS_SELL_BOOKING_COMPLETED", write_once=True)
        conv.write_metric("CROSS_SELL_SITE_BOOKED", conv.variant_name, write_once=True)
        conv.log.info(
            "cross_sell_booking_completed",
            original_site=conv.state.cross_sell_original_variant,
            booking_site=conv.variant_name,
        )

    conv.state.had_successful_booking = True
    conv.state.pop("res_token", None)
    conv.state.pop("held_slot", None)
    conv.state.pop("cross_sell_asked_site", None)

    # Build instructional message for LLM
    provider_status = str(booking.get("status") or "").lower().replace("_", " ")
    requires_payment = conv.state.get("cancellation_type") in PAYMENT_POLICIES or any(
        word in provider_status for word in ("pending", "payment", "unpaid", "deposit")
    )
    conv.state.booking_payment_state = {
        "reservation_id": booking.get("reservation_id"),
        "provider_status": booking.get("status"),
        "requires_payment_followup": requires_payment,
        "delivery_confirmed": False,
    }
    # OpenTable texts a real booking's confirmation, with any payment link, to the mobile it was
    # given when the guest was opted in (sms_notifications_opt_in follows get_sms_enabled).
    texted = (
        conv.state.get("restaurant_provider_mode") == "connected"
        and get_sms_enabled(conv)
        and is_valid_potential_mobile_number(country_code_int, str(phone_number_int))
    )
    payment_action = _PAYMENT_ACTIONS.get(
        conv.state.get("cancellation_type"), "complete the payment"
    )
    if requires_payment:
        conv.write_metric("BOOKING_PENDING_PAYMENT")
        output = (
            f"Tell the caller the booking is made, but it's only secured once they {payment_action}."
            f"{_pending_amount_note(conv)} Don't say it's paid."
        )
    else:
        output = (
            "Tell the caller in one short sentence that they're booked. Don't repeat the date, "
            "time, party size, name, number, table or experience: they confirmed those already."
        )

    # Seating the caller didn't pick is news; the seating they picked was confirmed with the slot.
    seating = booking.get("table_type")
    chosen = str(conv.state.get("table_type") or "").strip().lower()
    if isinstance(seating, str) and seating.strip().lower() not in {
        "",
        "default",
        "standard",
        "n/a",
        "-",
        chosen,
    }:
        if seating.strip().lower() == "bar":
            output += " Tell them this reservation is for seating at the bar."
        else:
            output += (
                f" Tell them the seating type is {spoken_table_type(seating.strip())}."
            )

    # Remind about dietary requirements - let the team know when they arrive
    if dietary_requirements:
        output = (
            output
            + " Remind the user to let the team know about any dietary requirements when they arrive."
        )

    # After a cross-sell the booking is not at the restaurant the caller rang.
    original_site = conv.state.get("cross_sell_original_variant")
    if original_site and conv.variant_name != original_site:
        booked_site_name = conv.variant.site_name or conv.variant_name
        output = (
            output
            + f" IMPORTANT: this booking is at {booked_site_name}, which is NOT the restaurant the"
            f" caller originally rang ({site_display_name(conv, original_site)}). You MUST name"
            f" {booked_site_name} when you confirm, so the caller knows which restaurant to go to."
        )

    if texted and requires_payment:
        output += (
            f" Tell them they'll get a text confirmation with a link to {payment_action}."
            " If they ask how, it's only through that link."
        )
    elif texted:
        output += " Tell them they'll get a text confirmation."
    elif get_sms_enabled(conv):
        output += " Mention a text confirmation only if this result says one was sent."
    else:
        output += " Don't mention texts: no text message, confirmation text or payment link was sent. Explain any outstanding payment requirement without inventing delivery arrangements."

    # The policy belongs to the slot just booked: left set, it would count as a payment the
    # caller hung up on (end_function), or hold the next booking's number to a mobile.
    conv.state.cancellation_type = None
    return create_normal_result(output + unsent_sms_reminder(conv))


_PAYMENT_ACTIONS = {
    "Hold": "add their card details",
    "Deposit": "pay the deposit",
    "Prepayment": "make the prepayment",
}


def _pending_amount_note(conv) -> str:
    """Name the amount quoted when the slot was held, so the caller hears what is outstanding.

    A deposit or no-show fee charged per guest is the party's total, with the per-person amount.
    With no amount known the agent is told not to name one: told to state an amount it did not
    have, it made one up.
    """
    cancellation_type = conv.state.get("cancellation_type")
    if cancellation_type == "Deposit":
        amount = _policy_amount(conv, "deposit_")
        line = (
            f" The outstanding deposit is {amount}; state this amount."
            if amount
            else ""
        )
    elif cancellation_type == "Hold":
        amount = _policy_amount(conv, "no_show_fee_")
        line = (
            f" If they don't show up, a no-show fee of {amount} is charged to their card; state "
            "this amount."
            if amount
            else ""
        )
    elif cancellation_type == "Prepayment":
        amount = _prepayment_amount(conv)
        line = (
            f" The outstanding prepayment is {amount}; state this amount."
            if amount
            else ""
        )
    else:
        return ""
    return line or " Don't mention an amount."


def _policy_amount(conv, state_prefix: str) -> str:
    """The deposit or no-show fee kept for the held slot, as said aloud; "" if none was."""
    amount = conv.state.get(f"{state_prefix}amount")
    currency = conv.state.get(f"{state_prefix}currency")
    if not amount or not currency:
        return ""
    return spoken_policy_amount(
        amount,
        conv.state.get(f"{state_prefix}per_person"),
        conv.state.get(f"{state_prefix}denominator"),
        currency,
    )


def _prepayment_amount(conv) -> str:
    """The held experience's total price, as said aloud; "" if it has none."""
    price_info = (conv.state.get("selected_experience") or {}).get("price_info")
    if not conv.state.get("total_price") or not price_info:
        return ""
    return spoken_amount(
        conv.state.total_price, price_info["multiplier"], price_info["currency_code"]
    )
