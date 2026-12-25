from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.booking_service import (
    Customer,
    ErrorCode,
    LookupBookingsRequest,
    get_booking_service,
)
from functions.config_utils import get_restaurant_id, is_faq_only
from functions.confirm_cancel_modify_utils import (
    experience_change_transfer_reason,
    format_bookings,
    get_locked_booking_transfer_reason,
    is_booking_in_past,
    record_intent,
    transfer_if_booking_locked,
)
from functions.cross_sell_utils import (
    find_bookings_at_other_sites,
    leave_booking,
    site_display_name,
)
from functions.phone_confirmation_utils import _number
from functions.result_helpers import (
    create_error_result,
    create_normal_result,
    create_transfer_result,
)
from functions.transfer_call import _transfer_required as transfer_call
from functions.write_booking_metric import write_booking_metric
from functions.write_confirmation_utils import _conversation_scope, confirmation_gate


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the confirm_cancel_modify_booking flow — use {{ft:handle_get_bookings}} inside that flow instead."
)
def get_bookings(conv: Conversation):
    pass


def _get_bookings(conv, intent):
    intent = (intent or "").strip().lower()
    if intent not in {"confirm", "cancel", "modify"}:
        return create_error_result(
            'intent must be "confirm", "cancel", or "modify". Ask the user what they want to do with their booking, then call handle_get_bookings again.'
        )

    # Each lookup starts at the restaurant the caller rang, or the site just booked on this call.
    if conv.state.get("bookings") or not conv.state.get("booking"):
        leave_booking(conv)
    conv.state.cca_intent = intent
    # A fresh lookup cannot reuse a question asked before it.
    conv.state.restaurant_write_proposal = None

    off = connector_flows.switched_off(conv, "confirm_cancel_modify_booking")
    if off:
        return create_transfer_result(off)

    switched_off = record_intent(conv, intent)
    if switched_off:
        return switched_off
    if intent == "confirm" and is_faq_only(conv):
        return create_transfer_result(transfer_call(conv, "confirm_booking_disabled"))

    metric_by_intent = {
        "confirm": "CONFIRM_INITIATED",
        "modify": "AMEND_INITIATED",
        "cancel": "CANCEL_INITIATED",
    }
    write_booking_metric(conv, metric_by_intent[intent], None, False)

    # The phone number is collected and validated beforehand by
    # {{ft:collect_phone_number}} — this only guards against being called
    # out of order. phone_number is seeded from the caller ID, so country_code
    # is what shows a number was validated.
    if not conv.state.get("phone_number") or not conv.state.get("country_code"):
        return create_error_result(
            "A phone number has not been collected yet. Call collect_phone_number first."
        )
    used_caller_number = conv.state.get("used_caller_number_for_lookup", False)

    def look_up():
        return _lookup_bookings(
            conv,
            phone_number=str(conv.state.phone_number),
            country_code=str(conv.state.country_code),
        )

    def look_up_upcoming():
        found = look_up()
        return found and {
            k: v for k, v in found.items() if not is_booking_in_past(conv, v)
        }

    bookings = look_up()
    if bookings is None:
        return create_transfer_result(transfer_call(conv, "lookup_booking_api_fail"))

    where = ""
    if all(is_booking_in_past(conv, booking) for booking in bookings.values()):
        here = conv.variant_name
        elsewhere = find_bookings_at_other_sites(conv, look_up_upcoming)
        if elsewhere is None:
            return create_transfer_result(
                transfer_call(conv, "lookup_booking_api_fail")
            )
        if elsewhere:
            conv.state.bookings = bookings = elsewhere
            switched_off = record_intent(conv, intent)
            if switched_off:
                return switched_off
            there = site_display_name(conv, conv.variant_name)
            where = (
                f"Found at {there}, not at {site_display_name(conv, here)}: name {there} when "
                "you mention it.\n"
            )

    if intent in {"modify", "cancel"}:
        filtered = {
            k: v for k, v in bookings.items() if not is_booking_in_past(conv, v)
        }
        if bookings and not filtered:
            action = "modified" if intent == "modify" else "cancelled"
            noun = "a booking" if len(bookings) == 1 else "bookings"
            pronoun = "it has" if len(bookings) == 1 else "they have"
            return create_normal_result(
                f"Tell the user you found {noun} under their number, but {pronoun} already passed so "
                f"{'it' if len(bookings) == 1 else 'they'} can't be {action}. Ask if there's anything else you can help with."
            )
        bookings = filtered

    conv.state.bookings = bookings
    if bookings:
        number = _number(conv, f"+{conv.state.country_code}{conv.state.phone_number}")
        if number:
            conv.state.restaurant_lookup_contact = {
                "scope": _conversation_scope(conv),
                "number": number,
                "source": "lookup",
                "location": conv.variant_name,
                "record_ids": list(bookings),
            }
    formatted_bookings = format_bookings(conv, bookings)
    # Kept in state: project-specific prompts read $formatted_bookings.
    conv.state.formatted_bookings = formatted_bookings
    bookings_list = list(bookings.values())
    num_bookings = len(bookings_list)

    if intent == "confirm" and num_bookings:
        write_booking_metric(conv, "SUCCESSFUL_CONFIRM", None, True)

    if intent == "modify" and bookings_list:
        # Only experience bookings the agent can't change itself hand off here.
        reasons = [
            experience_change_transfer_reason(conv, booking)
            for booking in bookings_list
        ]
        if all(reasons):
            return create_transfer_result(transfer_call(conv, reasons[0]))

    # If the restaurant has locked every booking for this change, hand off now
    # rather than after the caller has chosen a booking and a new time.
    if bookings_list and all(
        get_locked_booking_transfer_reason(booking, intent) for booking in bookings_list
    ):
        if num_bookings == 1:
            conv.state.booking = bookings_list[0]
        return transfer_if_booking_locked(conv, bookings_list[0], intent)

    if num_bookings == 0:
        if used_caller_number:
            return create_normal_result(
                "Tell the user you couldn't find a booking under the number they're calling from. "
                "Ask if they used a different phone number when making the booking, then call collect_phone_number with that number, then handle_get_bookings again. "
                "If they didn't, offer to make a new booking for them instead."
            )
        return create_normal_result(
            "Tell the user you couldn't find any bookings under that number. "
            "Ask if they have a different number, then call collect_phone_number with it, then handle_get_bookings again. "
            "If they do not, offer to make a new booking for them instead; "
            "don't end with only asking if there's anything else."
        )

    if num_bookings == 1:
        conv.state.booking = bookings_list[0]
        if intent == "cancel":
            # The read-back is asked here, so the first question the caller answers is the one
            # that cancels.
            next_step = confirmation_gate(
                conv,
                "cancel",
                {"variant": conv.variant_name, "booking": conv.state.booking},
                False,
            )
        elif intent == "modify":
            next_step = (
                "If they've said what to change, go straight to it; otherwise read the details "
                "back and ask what they'd like to change. Do not ask whether it's the right "
                "booking: the change's readback names it. Call handle_check_availability first if "
                "the date, time or party size is changing, then handle_modify_booking."
            )
        else:
            next_step = (
                "Read the details back and confirm this is the right booking. "
                "If they want to cancel, call handle_cancel_booking with this booking ID. "
                "If they want to modify date, time, party size, or notes, call handle_check_availability first if the date, time or party size is changing, then handle_modify_booking. "
                "If they only wanted to check it, confirm the details, then ask whether they'd like to change anything about it."
            )
        return create_normal_result(
            f"{where}You found the user's booking:\n{formatted_bookings}\n\n{next_step}"
        )

    return create_normal_result(
        f"{where}You found {num_bookings} bookings:\n{formatted_bookings}\n\n"
        "Read them back briefly and ask which one they mean. Once they pick, use that booking ID "
        "with handle_check_availability, handle_cancel_booking or handle_modify_booking. "
        "Do not guess."
    )


def _lookup_bookings(conv, phone_number: str, country_code: str):
    booking_service = get_booking_service(conv)

    try:
        phone_number_int = int(str(phone_number).removeprefix("0"))
        country_code_int = int(country_code)
    except (ValueError, TypeError, AttributeError) as e:
        conv.log.warning(
            "Invalid phone number or country code in get_bookings",
            phone_number=phone_number,
            country_code=country_code,
            error=str(e),
            is_pii=True,
        )
        return {}

    customer = Customer(phone_number=phone_number_int, country_code=country_code_int)
    request = LookupBookingsRequest(
        restaurant_id=get_restaurant_id(conv), customer=customer
    )
    response = booking_service.lookup_bookings(request)

    if not response.success:
        if response.error_code in {
            ErrorCode.INVALID_TOKEN,
            ErrorCode.PERMISSION_DENIED,
        }:
            conv.log.error(
                "API authentication/authorization error", error_code=response.error_code
            )
            return None
        if response.error_code in {
            ErrorCode.ILLEGAL_PHONE_NUMBER,
            ErrorCode.MISSING_PHONE_NUMBER,
        }:
            conv.log.warning(
                "Invalid phone number or missing phone entity",
                error_code=response.error_code,
            )
            return {}
        conv.log.error("Unhandled API error", error_code=response.error_code)
        return None

    return response.data.bookings if response.data else {}
