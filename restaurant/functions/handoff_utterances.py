from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import HoursType, get_booking_service
from functions.config_utils import (
    get_current_time,
    get_max_party_size,
    get_restaurant_id,
)

# How an LLM words the line before a transfer, on a call that isn't in English (transfer_call).
HANDOFF_PROMPTS = {
    "default": "Say you're putting them through to the restaurant team now, and ask them to hold. Don't make up a reason.",
    "ooh_transfer_enabled": "Say that as it's outside opening hours nobody may pick up, but you're putting them through to the restaurant team now, and ask them to hold. Don't make up a reason.",
}


# The base prompts above forbid guessing why a transfer is happening, so a reason
# with no note here can only ever produce a silent handoff. A caller who asked to
# book a table and got transferred without explanation has no idea what happened,
# so reasons the caller can act on carry an explicit instruction to state them.
HANDOFF_REASON_NOTES = {
    "payment_link_delivery_unavailable": "the reservation requires a payment or card-detail follow-up that cannot be completed on this call, so the restaurant team must finish it; no reservation or payment has been made by this attempt",
    # Party size. These transfers go to the restaurant's own number, not to an events
    # team; event inquiries are a separate flow that never uses this reason.
    "restaurant_max_group_size": (
        "the party{party_size_clause} is larger than can be booked directly, so the restaurant "
        "team handles it{limit_clause}"
    ),
    "private_dining": "the restaurant team handles private dining and event enquiries",
    # The restaurant has to do it
    "cancel_booking_requires_host": (
        "this booking cannot be cancelled on this call and has to be cancelled by the restaurant team"
    ),
    "update_booking_requires_host": "this change has to be made by the restaurant team",
    "cancel_experience_booking": (
        "the caller's booking is an experience booking, and experience bookings cannot be cancelled "
        "on this call; only the restaurant team can cancel them"
    ),
    "update_experience_booking": (
        "this change to the caller's experience booking has to be made by the restaurant team"
    ),
    # Turned off for this restaurant
    "make_booking_disabled": "new bookings are not taken on this line",
    "amend_booking_disabled": "booking changes are not made on this line",
    "cancel_booking_disabled": "cancellations are not made on this line",
    "confirm_booking_disabled": "bookings cannot be checked on this line",
    "manage_booking_disabled": "bookings cannot be checked, changed or cancelled on this line",
    "large_party_inquiry_disabled": (
        "private dining and event enquiries are handled by the restaurant team, not on this line"
    ),
    "take_order_disabled": "pickup orders are not taken on this line",
    "take_message_disabled": "messages for the manager are not taken on this line",
    # Something went wrong
    "order_api_fail": "you tried to place the order and it did not go through",
    "message_api_fail": "you tried to pass the message on and it did not go through",
    "check_availability_api_fail": "you cannot check availability at the moment",
    "lock_slot_api_fail": "you cannot hold that table at the moment",
    "make_booking_api_fail": "you cannot complete the booking at the moment",
    "update_booking_api_fail": "you cannot change the booking at the moment",
    "cancel_booking_api_fail": "you cannot cancel the booking at the moment",
    "lookup_booking_api_fail": "you cannot look the booking up at the moment",
    # The caller has just given every detail, so say the attempt was made and
    # failed; "cannot submit" sounds as if the agent never tried.
    "large_party_submission_failed": (
        "you tried to submit the event enquiry and it did not go through"
    ),
    "make_booking_phone_rejected": (
        "the booking system would not accept a phone number for the booking, and it cannot be "
        "made without one"
    ),
    "slot_taken_at_finalize": "that table was taken by someone else while you were talking",
    # Deliberately not "someone took it": a NO_AVAILABILITY on lock also fires when
    # the slot/combination was never bookable, so claiming contention would be a
    # guess presented to the caller as fact (AKT20-240).
    "slot_unavailable_at_lock": "that time is no longer available to book",
    # Nothing to work with
    "booking_not_found": "you cannot find a booking to work from",
    "phone_number_collection_failed": "you were not able to take a contact number",
    "phone_number_collection_failed_landline": (
        "you were not able to take a mobile number to text"
    ),
    "make_booking_in_the_past": "the date asked for has already passed",
    "update_booking_in_past": "the booking being changed has already passed",
    # Raised from topics, flow step prompts and rules.txt rather than Python, so the
    # original Python-only scan never saw them.
    "booked_online": "the restaurant team will look up their online booking",
    "phone_number_unknown": "the restaurant team will look for the booking without the phone number",
    "ood_loop": "you have not been able to make out what the caller is saying",
    "complaint": "the caller wants to make a complaint, which the restaurant team handles",
    "late": (
        "the caller will be more than 15 minutes late, and only the restaurant team can say "
        "whether the table can be held"
    ),
    "lost_property": "the caller is asking about lost property, which only the restaurant team can check",
    "take_out": (
        "takeaway, collection and delivery orders are not handled on this call; the restaurant "
        "team handles them"
    ),
    "you_called_me": (
        "the caller is returning a missed call, and only the restaurant team can tell who called them"
    ),
    "employee": "the caller works at the restaurant, and staff matters go to the restaurant team",
    "third_party_supplier": (
        "the caller is a supplier or contractor, and the restaurant team deals with suppliers"
    ),
}


def _party_size_limit_clause(conv: Conversation, party_size) -> str:
    """State the configured limit, or forbid naming one.

    Told only that the party is "too large", the handoff LLM invented a threshold
    from the caller's own number ("parties of 8 or more" at a restaurant whose
    limit is 6). The limit is stated only when this party is over it: the booking
    API can also reject a size with OVER_MAX_GROUP_SIZE, and its limit may differ.
    """
    try:
        max_party_size = get_max_party_size(conv)
        if party_size is not None and int(party_size) > max_party_size:
            return (
                f". Tell the caller that the largest party that can be booked directly is "
                f"{max_party_size}; do not describe the limit any other way"
            )
    except (ValueError, TypeError) as e:
        conv.log.warning("Could not read max party size for handoff note", error=str(e))
    return ". You do not know the exact size limit, so do not state one"


def get_handoff_reason_explanation(conv: Conversation, reason: str) -> str:
    """Return only the retained code-known task constraint, without LLM instructions."""
    template = HANDOFF_REASON_NOTES.get(reason)
    if not template:
        return ""
    party_size = conv.state.get("requested_party_size")
    return template.format(
        party_size_clause=f" of {party_size}" if party_size else "",
        limit_clause=_party_size_limit_clause(conv, party_size),
    )


def get_handoff_reason_note(conv: Conversation, reason: str) -> str:
    """Instructional note telling the handoff LLM why this transfer is happening.

    Returns "" for reasons with no caller-facing explanation, leaving the
    generic handoff wording untouched.
    """
    because = get_handoff_reason_explanation(conv, reason)
    if not because:
        return ""
    return f" Start by briefly giving this reason, keeping its meaning: {because}."


# The reason as said on an English call, before the transfer line or when no transfer is
# possible. Every reason with a note above has one: without it the caller only hears
# "let me transfer you" and never why.
HANDOFF_REASON_LINES = {
    "payment_link_delivery_unavailable": "This booking needs a payment or card follow-up that I can't complete on this call, so the restaurant team will finish it.",
    "restaurant_max_group_size": "{party} is larger than I can book directly{limit_sentence}, so the restaurant team will arrange it.",
    "private_dining": "The restaurant team handles private dining and event enquiries.",
    "cancel_booking_requires_host": "This booking can't be cancelled on this call; it has to be cancelled by the restaurant team.",
    "update_booking_requires_host": "This change has to be made by the restaurant team.",
    "cancel_experience_booking": "This is an experience booking, and only the restaurant team can cancel it.",
    "update_experience_booking": "This change to your experience booking has to be made by the restaurant team.",
    "make_booking_disabled": "Bookings aren't taken on this line.",
    "amend_booking_disabled": "Booking changes aren't made on this line.",
    "cancel_booking_disabled": "Cancellations aren't made on this line.",
    "confirm_booking_disabled": "I can't check bookings on this line.",
    "manage_booking_disabled": "I can't check, change or cancel bookings on this line.",
    "large_party_inquiry_disabled": "The restaurant team handles private dining and event enquiries.",
    "large_party_submission_failed": "I couldn't send that event enquiry through.",
    "phone_number_collection_failed": "I couldn't take down a contact number.",
    "phone_number_collection_failed_landline": "I couldn't take down a mobile number to text.",
    "take_order_disabled": "Pickup orders aren't taken on this line.",
    "take_message_disabled": "I can't take messages on this line.",
    "order_api_fail": "I couldn't put that order through just now.",
    "message_api_fail": "I couldn't pass that message on just now.",
    "check_availability_api_fail": "I can't check availability at the moment.",
    "lock_slot_api_fail": "I can't hold that table at the moment.",
    "make_booking_api_fail": "I can't complete the booking right now.",
    "update_booking_api_fail": "I can't change the booking right now.",
    "cancel_booking_api_fail": "I can't cancel the booking right now.",
    "lookup_booking_api_fail": "I can't look the booking up right now.",
    "make_booking_phone_rejected": "The booking system wouldn't accept a phone number, and the booking can't be made without one.",
    "slot_taken_at_finalize": "That table was taken by someone else while we were talking.",
    "slot_unavailable_at_lock": "That time is no longer available to book.",
    "booking_not_found": "I can't find a booking to work from.",
    "make_booking_in_the_past": "That date has already passed.",
    "update_booking_in_past": "That booking has already passed.",
    "booked_online": "I can only look bookings up by phone number on this call, so the restaurant team will find it.",
    "phone_number_unknown": "I can only look bookings up by phone number on this call, so the restaurant team will find it.",
    "complaint": "The restaurant team handles complaints.",
    "late": "Only the restaurant team can say whether the table can be held.",
    "lost_property": "Only the restaurant team can check lost property.",
    "take_out": "Takeaway, collection and delivery orders aren't handled on this call.",
    "you_called_me": "Only the restaurant team can tell who called you.",
    "ood_loop": "I'm having trouble making out what you're saying.",
    "employee": "The restaurant team handles staff matters.",
    "third_party_supplier": "The restaurant team deals with suppliers.",
}


def is_english(conv) -> bool:
    return str(conv.state.language).lower().startswith("en")


def get_handoff_reason_line(conv: Conversation, reason: str) -> str:
    """The caller-facing reason, or "" when there is none or the call is not in English."""
    template = HANDOFF_REASON_LINES.get(reason)
    if not template or not is_english(conv):
        return ""
    party_size = conv.state.get("requested_party_size")
    limit_sentence = ""
    try:
        max_party_size = get_max_party_size(conv)
        if party_size is not None and int(party_size) > max_party_size:
            limit_sentence = f"; the largest party I can book is {max_party_size}"
    except (ValueError, TypeError):
        pass
    try:
        size = f" of {int(party_size)}" if party_size else ""
    except (ValueError, TypeError):
        size = ""
    party = f"A party{size}" if size else "Your party"
    return template.format(party=party, limit_sentence=limit_sentence)


def get_closed_line(conv: Conversation, transfer_disabled: bool) -> str:
    """Out of staff hours: say so, and when nobody can take the call, when to call back."""
    if not is_english(conv) or not conv.state.get("staff_unavailable"):
        return ""
    if not transfer_disabled:
        return "We're outside our usual hours, so a member of staff may not be available to pick up."
    callback = conv.state.get("staff_callback")
    if isinstance(callback, dict) and callback.get("hours"):
        return (
            "The restaurant team isn't available right now. You can call back "
            f"{callback.get('day')} to speak to a member of staff; the hours are {callback['hours']}."
        )
    return "The restaurant team isn't available right now."


def _get_next_staff_availability(conv, booking_service, restaurant_id):
    now = get_current_time(conv)
    current_time_of_day = now.time()

    today_intervals = booking_service.get_opening_intervals(
        restaurant_id, now, HoursType.STAFF_HOURS
    )
    # staff_hours has no entry at all for today - fall back to opening_hours.
    # An explicit `[]` (staff closed today) is distinct from this and must not fall back.
    if today_intervals is None:
        today_intervals = booking_service.get_opening_intervals(
            restaurant_id, now, HoursType.OPENING_HOURS
        )

    # A close before the open runs past midnight, so it is still ahead of any time today.
    if today_intervals and any(
        interval["close"] > current_time_of_day or interval["close"] < interval["open"]
        for interval in today_intervals
    ):
        return "today", booking_service.get_staff_hours_natural_language(
            restaurant_id, now
        )

    tomorrow = now + timedelta(days=1)
    return "tomorrow", booking_service.get_staff_hours_natural_language(
        restaurant_id, tomorrow
    )


def get_handoff_prompt(
    conv: Conversation, is_ooh: bool = False, transfer_disabled: bool = False
):
    """The wording prompt for transfers on this call, "" when there are none: deflections say
    fixed lines. Also records what those lines need: staff availability and when to call back."""
    conv.state.staff_unavailable = bool(is_ooh)
    if is_ooh and transfer_disabled:
        booking_service = get_booking_service(conv)
        restaurant_id = get_restaurant_id(conv)
        day_label, hours_str = _get_next_staff_availability(
            conv, booking_service, restaurant_id
        )
        conv.state.staff_callback = {"day": day_label, "hours": hours_str}
        return ""
    elif is_ooh:
        return HANDOFF_PROMPTS["ooh_transfer_enabled"]
    else:
        return HANDOFF_PROMPTS["default"]


@func_description(
    "Not called by agent. Handoff utterance repository, handoff config utils"
)
def handoff_utterances(conv: Conversation):
    return
