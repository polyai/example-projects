import datetime as dt

from _gen import *  # <AUTO GENERATED>
from functions.config_utils import (
    get_amend_booking_enabled,
    get_cancel_booking_enabled,
    get_current_time,
    get_timezone,
)
from functions.result_helpers import create_transfer_result
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import (
    DEFAULT_CURRENCY_DENOMINATOR,
    get_site_currency,
    spoken_amount,
)


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Helper functions for booking lookup and formatting"
)
def confirm_cancel_modify_utils(conv: Conversation):
    pass


# OpenTable sets is_modifiable / is_cancellable to False on a booking the
# restaurant has locked (for example, one close to its start time), and refuses
# any change or cancellation of it with RedirectToHost. Checking the flags as
# soon as the booking is known hands the caller to the team before they pick a
# new time or confirm a cancellation that cannot go through. Only an explicit
# False counts, so a booking without the flags goes ahead as before.
LOCKED_BOOKING_CHECKS = {
    "modify": ("is_modifiable", "update_booking_requires_host"),
    "cancel": ("is_cancellable", "cancel_booking_requires_host"),
}


def get_locked_booking_transfer_reason(booking, intent) -> str | None:
    """Return the transfer reason when the restaurant has locked this booking for the intent."""
    check = LOCKED_BOOKING_CHECKS.get(intent)
    if not check or not isinstance(booking, dict):
        return None
    flag, reason = check
    return reason if booking.get(flag) is False else None


def transfer_if_booking_locked(conv, booking, intent):
    """Return a transfer result if the restaurant has locked this booking for the intent, else None."""
    reason = get_locked_booking_transfer_reason(booking, intent)
    if not reason:
        return None
    conv.log.warning(
        "Booking locked by the restaurant, transferring before collecting changes",
        intent=intent,
        reservation_id=booking.get("reservation_id"),
        transfer_reason=reason,
    )
    return create_transfer_result(transfer_call(conv, reason))


# Policies that take the guest's money when the booking is made. Changing such an experience
# booking can charge or refund them, so the restaurant team makes the change.
UPFRONT_PAYMENT_POLICIES = frozenset({"Deposit", "Prepayment"})


def _whole(value):
    """A whole number as an int: conversation state can hand numbers back as floats."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def get_booking_experience(conv, booking) -> dict | None:
    """The active experience an experience booking is for, or None."""
    experience_id = (
        _whole(booking.get("experience_id")) if isinstance(booking, dict) else None
    )
    if not experience_id:
        return None
    experiences = conv.state.get("active_experiences") or {}
    for key in (experience_id, str(experience_id)):
        if key in experiences:
            return experiences[key]
    return None


def experience_change_transfer_reason(conv, booking) -> str | None:
    """The transfer reason when only the restaurant team can change this experience booking.

    The agent changes an experience booking itself only when the experience is in the site's
    active list with a version (OpenTable needs its current version), has at most one price
    (with more, OpenTable needs the party's split across them, which a lookup doesn't return),
    and the guest paid nothing when booking. None for those and for standard bookings.
    """
    if not isinstance(booking, dict) or not booking.get("experience_id"):
        return None
    experience = get_booking_experience(conv, booking)
    if (
        not experience
        or not experience.get("bookable", True)
        or not experience.get("version")
    ):
        return "update_experience_booking"
    price_info = experience.get("price_info") or {}
    if (
        len(price_info.get("prices") or []) > 1
        or price_info.get("prepayment_required")
        or booking.get("prepaid_amount")
        or booking.get("cancellation_type") in UPFRONT_PAYMENT_POLICIES
    ):
        return "update_experience_booking"
    return None


def experience_for_change(experience, party_size) -> dict:
    """The experience OpenTable needs on a date, time or party size change, in whole numbers."""
    data = {
        "id": int(experience["experience_id"]),
        "version": int(experience["version"]),
    }
    prices = (experience.get("price_info") or {}).get("prices") or []
    if prices:
        data["party_size_per_price_type"] = [
            {"id": _whole(prices[0]["price_id"]), "count": int(party_size)}
        ]
    return data


def experience_on_change(conv, booking, when, party_size) -> dict | None:
    """The experience the change's PUT names, or None.

    OpenTable refuses a date, time or party size change to an experience booking unless the PUT
    names the experience; notes change without it. None for a standard booking, for an
    experience that isn't active (that change goes to the team) and for a notes-only change,
    which callers can send with the booking's own date, time and party size. `when` is the new
    local time as YYYY-MM-DDTHH:MM.
    """
    experience = get_booking_experience(conv, booking)
    if not experience:
        return None
    old = dt.datetime.fromisoformat(str(booking["date_time"])).strftime(
        "%Y-%m-%dT%H:%M"
    )
    if when == old and int(party_size) == int(_whole(booking.get("party_size")) or 0):
        return None
    return experience_for_change(experience, party_size)


def record_intent(conv, intent):
    """Record what the caller is doing now, and apply that action's on/off switch.

    The lookup checks amend_booking_enabled / cancel_booking_enabled against the intent it
    was called with. A caller who looked a booking up to confirm it and then changes or
    cancels it reaches the change / cancel tools without a new lookup, so the switch is
    checked here too. Returns a transfer result when the action is turned off.
    """
    conv.state.cca_intent = intent
    if intent == "modify" and not get_amend_booking_enabled(conv):
        return create_transfer_result(transfer_call(conv, "amend_booking_disabled"))
    if intent == "cancel" and not get_cancel_booking_enabled(conv):
        return create_transfer_result(transfer_call(conv, "cancel_booking_disabled"))
    return None


def is_booking_in_past(conv, booking) -> bool:
    """Check if a booking's date_time is in the past."""
    # Outside the try: a site with no valid timezone fails loudly, not as "not in the past".
    timezone = get_timezone(conv)
    try:
        booking_datetime_str = booking.get("date_time")
        if not booking_datetime_str:
            return False

        booking_datetime = dt.datetime.fromisoformat(booking_datetime_str)

        # Conversation clock, so test-clock fixture bookings don't flip to past.
        now = get_current_time(conv)

        # If booking datetime is naive, assume it's in restaurant timezone
        if booking_datetime.tzinfo is None:
            booking_datetime = booking_datetime.replace(tzinfo=timezone)

        return booking_datetime < now
    except ValueError, TypeError:
        return False


def format_booking(conv, booking):
    parsed_datetime = dt.datetime.fromisoformat(booking.get("date_time", ""))
    formatted_date = parsed_datetime.strftime("%A, %B %d, %Y")
    try:
        days = (parsed_datetime.date() - get_current_time(conv).date()).days
    except (AttributeError, TypeError, ValueError):
        days = None
    if days in (0, 1):
        # Callers name bookings by "tonight"/"tomorrow"; say it so the match is plain.
        formatted_date = f"{'today' if days == 0 else 'tomorrow'}, {formatted_date}"
    formatted_time = parsed_datetime.strftime("%H:%M")
    result = (
        f"Date: {formatted_date}; "
        f"Time: {formatted_time}; "
        f"Party Size: {booking.get('party_size', 0)}; "
        f"Number of People: {booking.get('party_size', 0)}; "
    )
    name = " ".join(
        str(booking.get(k) or "").strip() for k in ("first_name", "last_name")
    ).strip()
    if name:
        result += f"Name: {name}; "

    # Add experience name if this is an experience booking
    if booking.get("experience_id"):
        experience_id = booking.get("experience_id")
        experience_name = None
        # Try to look up experience name from active_experiences if available
        if conv.state.active_experiences:
            experience = conv.state.active_experiences.get(experience_id)
            if experience:
                experience_name = experience.get("name")
        if experience_name:
            result += f"Experience: {experience_name} (ID: {experience_id}); "
        else:
            result += f"Experience ID: {experience_id}; "

    # Add prepaid status if applicable; the booking gives only the amount, in the site's currency.
    if booking.get("prepaid_amount"):
        currency = get_site_currency(conv)
        if currency:
            prepaid = spoken_amount(
                booking["prepaid_amount"], DEFAULT_CURRENCY_DENOMINATOR, currency
            )
            result += f"Prepaid: Yes ({prepaid}); "
        else:
            # No currency known: the amount is not quoted (get_site_currency logs it).
            result += "Prepaid: Yes; "

    # Add cancellation policy/deposit status if applicable
    cancellation_type = booking.get("cancellation_type")
    if cancellation_type:
        if cancellation_type == "Deposit":
            result += "Cancellation Policy: Deposit required; "
        elif cancellation_type == "Hold":
            result += "Cancellation Policy: Credit card hold required; "
        elif cancellation_type == "Prepayment":
            result += "Cancellation Policy: Prepayment required; "
        else:
            result += f"Cancellation Policy: {cancellation_type}; "

    result += (
        f"Special Requests: {booking.get('special_request', 'None')}; "
        f"Booking ID: {booking.get('reservation_id', '')}"
    )
    return result


def format_bookings(conv, bookings):
    formatted_bookings = ""
    # bookings can be a dict[str, dict] (from state.bookings) or a list[dict] (from filtered results)
    # If it's a dict, iterate over values; if it's a list, iterate directly
    bookings_iter = bookings.values() if isinstance(bookings, dict) else bookings
    for booking in bookings_iter:
        formatted_booking = format_booking(conv, booking)
        formatted_bookings += formatted_booking + "\n\n"
    return formatted_bookings.strip()


def resolve_booking(conv, booking_id: str):
    """Find a loaded booking by reservation ID."""
    if (
        conv.state.get("booking")
        and conv.state.booking.get("reservation_id") == booking_id
    ):
        return conv.state.booking
    return (conv.state.get("bookings") or {}).get(booking_id)


def get_selected_booking(conv):
    """The booking the caller is working on, when it is one of the bookings just looked up."""
    booking = conv.state.get("booking")
    bookings = conv.state.get("bookings") or {}
    if isinstance(booking, dict) and booking.get("reservation_id") in bookings:
        return booking
    return None
