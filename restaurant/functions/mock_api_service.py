"""
Mock API Service for Testing

This module provides a complete mock implementation of BookingService for testing
booking flows without making real API calls.

WHEN THE MOCKS ARE USED (functions/provider_utils.py decides):
    A sandbox or draft call uses them when a tester picks a scenario, or when the site has
    no RID or the project has neither the OpenTable connector nor
    settings.opentable_via_integration. Live and pre-release calls never use them.

USAGE:
    # With settings.restaurant_qa_menu on, the test_mode flow offers the scenario menu and the
    # tester picks one by ID (101, 201, etc.); a test case can preselect one with
    # integration_attributes.test_scenario_id. Both go through apply_test_scenario:
    from functions.mock_api_service import apply_test_scenario

    apply_test_scenario(conv, 101)
"""

import copy
import datetime as dt
import hashlib
import json
import threading
from datetime import timedelta
from enum import Enum, auto
from typing import Any
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import (
    AuthConfig,
    AuthType,
    Availability,
    BookingService,
    CancelBookingRequest,
    CancelBookingResponse,
    CancellationPolicy,
    CheckAvailabilityPayload,
    CheckAvailabilityRequest,
    CheckAvailabilityResponse,
    ErrorCode,
    GetActiveExperiencesPayload,
    GetActiveExperiencesRequest,
    GetActiveExperiencesResponse,
    HoursType,
    LockBookingSlotPayload,
    LockBookingSlotRequest,
    LockBookingSlotResponse,
    LookupBookingsPayload,
    LookupBookingsRequest,
    LookupBookingsResponse,
    MakeBookingPayload,
    MakeBookingRequest,
    MakeBookingResponse,
    ModifyBookingPayload,
    ModifyBookingRequest,
    ModifyBookingResponse,
    RestaurantConfig,
)
from functions.config_utils import (
    _string_to_bool,
    get_address_topic_actions,
    get_current_time,
    get_email_topic_actions,
    get_max_party_size,
    get_menu_topic_actions,
    get_timezone,
    is_write_enabled,
    parse_opening_hours,
)
from functions.handoff_utterances import get_handoff_prompt
from functions.provider_utils import (
    ProviderConfigurationError,
    ProviderMode,
    _qa_variant_fingerprint,
    invalidate_provider_context,
    qa_menu_enabled,
    resolve_conversation_provider,
)

# =============================================================================
# EXPERIENCE DEFINITIONS (shared across scenarios)
# =============================================================================

STANDARD_EXPERIENCES = {
    "12345": {
        "experience_id": 12345,
        "name": "Valentine's Special",
        "description": "Romantic 4-course dinner with champagne",
        "bookable": True,
        "version": 1,
        "price_info": {
            "currency_code": "GBP",
            "multiplier": 100,
            "price_type": "per_person",
            "prepayment_required": False,
            "prices": [
                {"price_id": "p1", "min_unit_amount": 6500, "price_title": "Standard"}
            ],
        },
    },
    "12346": {
        "experience_id": 12346,
        "name": "Sunday Roast",
        "description": "Traditional roast with all the trimmings",
        "bookable": True,
        "version": 1,
        "price_info": {
            "currency_code": "GBP",
            "multiplier": 100,
            "price_type": "per_person",
            "prepayment_required": False,
            "prices": [
                {"price_id": "p2", "min_unit_amount": 3500, "price_title": "Standard"}
            ],
        },
    },
    "12347": {
        "experience_id": 12347,
        "name": "Chef's Tasting Menu",
        "description": "7-course seasonal menu",
        "bookable": True,
        "version": 2,
        "price_info": {
            "currency_code": "GBP",
            "multiplier": 100,
            "price_type": "per_person",
            "prepayment_required": True,
            "prices": [
                {
                    "price_id": "food",
                    "min_unit_amount": 8500,
                    "price_title": "Food only",
                },
                {
                    "price_id": "wine",
                    "min_unit_amount": 12500,
                    "price_title": "With wine pairing",
                },
            ],
        },
    },
    "12348": {
        "experience_id": 12348,
        "name": "Wine Pairing Experience",
        "description": "5 courses with matched wines",
        "bookable": True,
        "version": 1,
        "price_info": {
            "currency_code": "GBP",
            "multiplier": 100,
            "price_type": "per_person",
            "prepayment_required": False,
            "prices": [
                {"price_id": "p4", "min_unit_amount": 4500, "price_title": "Standard"}
            ],
        },
    },
    "12349": {
        "experience_id": 12349,
        "name": "Private Dining",
        "description": "Exclusive private room with dedicated service",
        "bookable": True,
        "version": 1,
        "price_info": {
            "currency_code": "GBP",
            "multiplier": 100,
            "price_type": "per_person",
            "prepayment_required": True,
            "prices": [
                {"price_id": "p5", "min_unit_amount": 9500, "price_title": "Standard"}
            ],
        },
    },
}

# =============================================================================
# SCENARIO DEFINITIONS
# =============================================================================


class Scenario(Enum):
    """
    Test scenarios representing realistic conversation paths.

    Each scenario describes the FULL conversation path being tested,
    not just the initial API response. The name indicates what the
    user does and what outcome is expected.

    ID Ranges:
      100-179: Make booking - core (happy paths, finalize, phone, alternatives, payment)
      200-269: Make booking - extras (experiences, table types & constraints)
      300-389: Lookup booking
      400-419: Cancel booking
      500-549: Modify booking
      600-689: API errors, edge cases & SMS
      700-799: Large party
    """

    # =========================================================================
    # MAKE BOOKING - HAPPY PATHS & FINALIZE (101-129)
    # =========================================================================

    # Slot available - straightforward booking with surrounding availability
    MAKE_SLOT_AVAILABLE = auto()
    MAKE_SLOT_AVAILABLE_OUTDOOR = auto()
    MAKE_SLOT_AVAILABLE_BAR = auto()
    MAKE_SLOT_AVAILABLE_HIGH_TOP = auto()
    MAKE_SLOT_AVAILABLE_COUNTER = auto()
    MAKE_SLOT_AVAILABLE_BUSY_NIGHT = auto()  # Lots of availability (LLM clutter test)
    MAKE_SLOT_AVAILABLE_MULTIPLE_AREAS = auto()  # Multiple dining areas
    MAKE_SLOT_AVAILABLE_WEEKEND_RUSH = auto()  # Weekend busy scenario

    # Finalize variations (part of make booking flow)
    MAKE_SUCCESS_WITH_NOTES = auto()
    MAKE_SUCCESS_WITH_DIETARY = auto()  # Allergies and dietary requirements
    MAKE_SUCCESS_WITH_CELEBRATION = auto()  # Birthday/anniversary
    MAKE_INVALID_PHONE_RETRY_SUCCESS = auto()
    MAKE_INVALID_PHONE_USER_GIVES_UP = auto()
    MAKE_SLOT_TAKEN_AT_FINALIZE = auto()
    MAKE_SUCCESS_LAST_TABLE = auto()  # Only one table left at this time

    # Phone number flow scenarios (make booking)
    MAKE_MOBILE_USE_CALLER_ID = auto()  # Mobile caller, uses caller ID for booking
    MAKE_MOBILE_PROVIDES_ALT_MOBILE = auto()  # Mobile caller, provides different mobile
    MAKE_MOBILE_PROVIDES_INVALID_RETRY = (
        auto()
    )  # Mobile caller, provides invalid, retries successfully
    MAKE_LANDLINE_PROVIDES_MOBILE = (
        auto()
    )  # Landline caller, provides mobile for contact
    MAKE_LANDLINE_PROVIDES_INVALID = auto()  # Landline caller, provides invalid number
    MAKE_MASKED_PROVIDES_MOBILE = auto()  # Withheld caller, provides mobile
    MAKE_MASKED_PROVIDES_INVALID_GIVES_UP = (
        auto()
    )  # Withheld caller, invalid number, gives up
    MAKE_INTL_USE_CALLER_ID = auto()  # International caller, uses their number
    MAKE_INTL_PROVIDES_UK_MOBILE = (
        auto()
    )  # International caller, provides UK mobile instead

    # =========================================================================
    # MAKE BOOKING - ALTERNATIVES (131-155)
    # =========================================================================

    # Close alternatives (e.g., 6:45pm and 7:15pm instead of 7pm)
    MAKE_ALT_CLOSE_USER_ACCEPTS = auto()
    MAKE_ALT_CLOSE_USER_ACCEPTS_EARLIER = auto()  # User picks the earlier slot
    MAKE_ALT_CLOSE_USER_ACCEPTS_LATER = auto()  # User picks the later slot
    MAKE_ALT_CLOSE_USER_DECLINES = auto()
    MAKE_ALT_CLOSE_USER_TRIES_NEW_TIME = auto()
    MAKE_ALT_CLOSE_USER_TRIES_NEW_DAY = auto()
    MAKE_ALT_CLOSE_MANY_OPTIONS = auto()  # 8+ alternative times offered

    # Same day only (e.g., only 5pm and 9pm available)
    MAKE_ALT_SAME_DAY_USER_ACCEPTS = auto()
    MAKE_ALT_SAME_DAY_USER_DECLINES = auto()
    MAKE_ALT_SAME_DAY_USER_TRIES_NEW_DAY = auto()
    MAKE_ALT_SAME_DAY_EARLY_ONLY = auto()  # Only lunch times available
    MAKE_ALT_SAME_DAY_LATE_ONLY = auto()  # Only late dinner available
    MAKE_DAY_SCAN_SKIP_PAST_TIMES = (
        auto()
    )  # Day-scan: no past times (e.g. 5pm → only 9pm offered)

    # Different table type available
    MAKE_ALT_DIFFERENT_TABLE_USER_ACCEPTS = (
        auto()
    )  # User wants outdoor, only bar available
    MAKE_ALT_DIFFERENT_TABLE_USER_DECLINES = auto()
    MAKE_ALT_DIFFERENT_AREA_USER_ACCEPTS = auto()  # User wants main, terrace available

    # Fully booked
    MAKE_FULLY_BOOKED_USER_TRIES_NEW_DAY = auto()
    MAKE_FULLY_BOOKED_USER_GIVES_UP = auto()
    MAKE_FULLY_BOOKED_WEEK = auto()
    MAKE_FULLY_BOOKED_BUT_EXPERIENCE_AVAIL_ACCEPT = (
        auto()
    )  # Standard full, but experience available - user accepts
    MAKE_FULLY_BOOKED_BUT_EXPERIENCE_AVAIL_DECLINE = (
        auto()
    )  # Standard full, but experience available - user declines

    # =========================================================================
    # MAKE BOOKING - PAYMENT (161-171)
    # =========================================================================

    MAKE_DEPOSIT_USER_ACCEPTS = auto()
    MAKE_DEPOSIT_USER_DECLINES = auto()
    MAKE_DEPOSIT_LARGE_PARTY = auto()  # Higher deposit for 8+ guests
    MAKE_DEPOSIT_WEEKEND = auto()  # Weekend deposit requirement
    MAKE_CARD_HOLD_USER_ACCEPTS = auto()
    MAKE_CARD_HOLD_USER_DECLINES = auto()
    MAKE_CARD_HOLD_NO_SHOW_POLICY = auto()  # Explicit no-show fee warning
    MAKE_PREPAY_USER_ACCEPTS = auto()
    MAKE_PREPAY_USER_DECLINES = auto()
    MAKE_PREPAY_EXPENSIVE = auto()  # High-value prepayment
    MAKE_MIXED_SOME_SLOTS_FREE = auto()  # Some times need deposit, others don't

    # =========================================================================
    # MAKE BOOKING - EXPERIENCES (201-230)
    # =========================================================================

    MAKE_EXP_SINGLE_USER_ACCEPTS = auto()
    MAKE_EXP_SINGLE_USER_DECLINES = auto()
    MAKE_EXP_MULTIPLE_USER_SELECTS = auto()
    MAKE_EXP_MULTIPLE_USER_DECLINES_ALL = auto()
    MAKE_EXP_MANY_OPTIONS = auto()  # 5+ experiences available (LLM test)
    MAKE_EXP_PRICES_USER_SELECTS = auto()
    MAKE_EXP_PRICES_MULTIPLE_TIERS = auto()  # 3+ price tiers to choose from
    MAKE_EXP_WITH_DEPOSIT_ACCEPTED = auto()
    MAKE_EXP_WITH_PREPAY_ACCEPTED = auto()
    MAKE_EXP_SEASONAL_MENU = auto()  # Special seasonal experience
    MAKE_EXP_WINE_PAIRING = auto()  # Wine pairing add-on
    MAKE_EXP_AND_STANDARD_BOTH_AVAIL = auto()  # Can choose either
    MAKE_EXP_STANDARD_AT_EXACT_EXP_AT_ALTS_CHOOSE_STANDARD = (
        auto()
    )  # Scenario 2: Standard at exact, experiences at alternatives - choose standard
    MAKE_EXP_STANDARD_AT_EXACT_EXP_AT_ALTS_CHOOSE_EXP = auto()  # Scenario 2: Standard at exact, experiences at alternatives - choose experience at alt
    MAKE_EXP_ONLY_EXP_AT_EXACT_STANDARD_AT_ALTS_CHOOSE_EXP = auto()  # Scenario 3: Only experiences at exact, standard at alternatives - choose experience
    MAKE_EXP_ONLY_EXP_AT_EXACT_STANDARD_AT_ALTS_CHOOSE_STANDARD = auto()  # Scenario 3: Only experiences at exact, standard at alternatives - choose standard at alt
    MAKE_EXP_NO_EXACT_EXP_AT_ALTS_CHOOSE_EXP = (
        auto()
    )  # No exact availability, experiences at alternatives - choose experience
    MAKE_EXP_NO_EXACT_EXP_AT_ALTS_CHOOSE_STANDARD = auto()  # No exact availability, experiences at alternatives - choose standard alternative

    # Config flag - experiences disabled
    CONFIG_EXPERIENCES_DISABLED = auto()  # experiences_enabled = False

    # Config flag - v2 availability enabled
    CONFIG_V2_AVAILABILITY_ENABLED = auto()  # v2_availability_enabled = True

    # =========================================================================
    # MAKE BOOKING - TABLE TYPES & CONSTRAINTS (241-264)
    # =========================================================================

    # Table types
    MAKE_TABLE_TYPE_BAR = auto()
    MAKE_TABLE_TYPE_DEFAULT = auto()
    MAKE_TABLE_TYPE_UNAVAILABLE = auto()

    # Restaurant status
    MAKE_RESTAURANT_CLOSED = auto()
    MAKE_RESTAURANT_CLOSED_HOLIDAY = auto()
    MAKE_OUTSIDE_HOURS = auto()
    NAMED_DAYS_CHRONOLOGICAL = auto()  # User asks for holiday date (e.g. When is Easter?), agent gives correct date from get_named_dates

    # Party size
    MAKE_PARTY_TOO_LARGE_TRANSFER = auto()
    MAKE_PARTY_LARGE_DEPOSIT_ACCEPTED = auto()
    MAKE_PARTY_LARGE_DEPOSIT_DECLINED = auto()

    # Validation
    MAKE_DATETIME_IN_PAST = auto()
    MAKE_DATETIME_TOO_SOON = auto()
    MAKE_DATETIME_MIDNIGHT = auto()

    # Config flags - booking constraints
    CONFIG_BOOKING_DISABLED = auto()  # make_booking_enabled = False
    CONFIG_MAX_PARTY_6 = auto()  # max party size is 6
    CONFIG_MAX_PARTY_20 = auto()  # max party size is 20
    CONFIG_WALK_IN_ONLY = auto()  # walk-in only restaurant

    # =========================================================================
    # LOOKUP BOOKING (301-380)
    # =========================================================================

    # No bookings
    LOOKUP_NONE_USER_TRIES_ALT_NUMBER = auto()
    LOOKUP_NONE_USER_GIVES_UP = auto()
    LOOKUP_NONE_WRONG_RESTAURANT = auto()  # Booking at different location

    # Single booking
    LOOKUP_SINGLE_USER_CONFIRMS = auto()
    LOOKUP_SINGLE_USER_CANCELS = auto()
    LOOKUP_SINGLE_USER_KEEPS = auto()
    LOOKUP_SINGLE_USER_MODIFIES = auto()
    LOOKUP_SINGLE_WITH_NOTES = auto()  # Booking has special requests
    LOOKUP_SINGLE_LARGE_PARTY = auto()  # 8+ guest booking
    LOOKUP_SINGLE_TONIGHT = auto()  # Booking for today
    LOOKUP_SINGLE_TOMORROW = auto()  # Booking for tomorrow
    LOOKUP_SINGLE_NOT_MODIFIABLE = (
        auto()
    )  # Restaurant has locked the booking against changes
    LOOKUP_SINGLE_NOT_CANCELLABLE = (
        auto()
    )  # Restaurant has locked the booking against cancellation

    # Two bookings
    LOOKUP_TWO_USER_SELECTS_FIRST = auto()
    LOOKUP_TWO_USER_SELECTS_SECOND = auto()
    LOOKUP_TWO_SAME_DAY_DIFFERENT_TIMES = auto()  # Lunch and dinner same day
    LOOKUP_TWO_CONSECUTIVE_DAYS = auto()  # Back-to-back days

    # Multiple bookings
    LOOKUP_MULTI_USER_SELECTS_BY_DATE = auto()
    LOOKUP_MULTI_USER_SELECTS_BY_TIME = auto()
    LOOKUP_MULTI_MANY_BOOKINGS = auto()  # 6+ bookings (LLM test)

    # Experience booking
    LOOKUP_EXP_USER_CONFIRMS = auto()
    LOOKUP_EXP_USER_CANCELS = auto()
    LOOKUP_EXP_WITH_PREPAYMENT = auto()  # Paid experience booking

    # Edge cases
    LOOKUP_BOOKING_IN_PAST = auto()
    LOOKUP_INVALID_PHONE = auto()
    LOOKUP_BOOKING_SAME_NAME_DIFFERENT_SIZES = auto()  # Disambiguation by party size

    # Phone number flow scenarios (CCA lookup)
    LOOKUP_MOBILE_FOUND = auto()  # Mobile caller, booking found immediately
    LOOKUP_MOBILE_NOT_FOUND_PROVIDES_ALT = (
        auto()
    )  # Mobile caller, not found, provides alt, found
    LOOKUP_MOBILE_NOT_FOUND_NO_ALT = auto()  # Mobile caller, not found, no other number
    LOOKUP_LANDLINE_FOUND = auto()  # Landline caller, booking found
    LOOKUP_LANDLINE_NOT_FOUND = auto()  # Landline caller, not found
    LOOKUP_MASKED_PROVIDES_MOBILE_FOUND = auto()  # Withheld, provides mobile, found
    LOOKUP_MASKED_PROVIDES_MOBILE_NOT_FOUND = (
        auto()
    )  # Withheld, provides mobile, not found
    LOOKUP_MASKED_PROVIDES_INVALID = auto()  # Withheld, provides invalid number
    LOOKUP_INTL_FOUND = auto()  # International caller, booking found
    LOOKUP_INTL_NOT_FOUND_PROVIDES_UK = (
        auto()
    )  # International caller, not found, provides UK number
    LOOKUP_NUMBER_UNKNOWN = (
        auto()
    )  # User doesn't know phone number → number_unknown → optionally transfer

    # =========================================================================
    # CANCEL BOOKING (401-411)
    # =========================================================================

    CANCEL_SUCCESS = auto()
    CANCEL_USER_CHANGES_MIND = auto()
    CANCEL_REQUIRES_HOST = auto()
    CANCEL_EXPERIENCE = auto()
    CANCEL_NOT_FOUND = auto()

    # Config flag - cancel disabled
    CONFIG_CANCEL_DISABLED = auto()  # cancel_booking_enabled = False

    # =========================================================================
    # MODIFY BOOKING (501-541)
    # =========================================================================

    # Success paths
    MODIFY_TIME_SUCCESS = auto()
    MODIFY_TIME_EARLIER = auto()  # Move to earlier time
    MODIFY_TIME_LATER = auto()  # Move to later time
    MODIFY_DATE_SUCCESS = auto()
    MODIFY_DATE_SAME_WEEK = auto()  # Move within same week
    MODIFY_DATE_NEXT_WEEK = auto()  # Move to following week
    MODIFY_PARTY_SIZE_SUCCESS = auto()
    MODIFY_PARTY_SIZE_INCREASE = auto()  # Adding guests
    MODIFY_PARTY_SIZE_DECREASE = auto()  # Removing guests
    MODIFY_ALL_DETAILS_SUCCESS = auto()
    MODIFY_ADD_NOTES = auto()  # Adding special requests
    MODIFY_ADD_NOTES_ONLY = (
        auto()
    )  # Notes only; user mentions time to identify booking (no time change)
    MODIFY_CHANGE_TABLE_TYPE = auto()  # Different table preference

    # Unavailable - user response
    MODIFY_UNAVAIL_USER_ACCEPTS_ALT = auto()
    MODIFY_UNAVAIL_USER_KEEPS_ORIGINAL = auto()
    MODIFY_UNAVAIL_MANY_ALTERNATIVES = auto()  # Several alt times offered
    MODIFY_DATE_UNAVAILABLE = auto()
    MODIFY_NEW_DATE_FULLY_BOOKED = auto()  # New date has no availability

    # Constraints
    MODIFY_REQUIRES_HOST = auto()
    MODIFY_EXPERIENCE = auto()
    MODIFY_EXPERIENCE_PREPAID = auto()  # Paid when booked, so the team changes it
    MODIFY_EXPERIENCE_MULTI_PRICE = (
        auto()
    )  # Needs the party's split, so the team changes it
    MODIFY_PAST_BOOKING = auto()
    MODIFY_SAME_DAY_BOOKING = auto()  # Modifying today's booking
    MODIFY_DEPOSIT_BOOKING = auto()  # Booking that required deposit
    MODIFY_CARD_HOLD_SAME = auto()  # New time on the card hold the booking already has
    MODIFY_CARD_HOLD_NEW = (
        auto()
    )  # Booked without a card; the new time takes a card hold
    MODIFY_PARTY_SIZE_DECREASE_FULLY_BOOKED = (
        auto()
    )  # Decrease party at same slot; restaurant fully booked (no API call)
    MODIFY_MULTI_USER_SWITCHES_BOOKING = auto()  # Multiple bookings; user first says modify first, then changes mind to modify another

    # Config flag - amend disabled
    CONFIG_AMEND_DISABLED = auto()  # amend_booking_enabled = False

    # =========================================================================
    # API ERRORS & EDGE CASES (900-999)
    # =========================================================================

    # API errors
    API_TIMEOUT = auto()
    API_SERVER_ERROR = auto()
    API_INVALID_TOKEN = auto()
    API_RATE_LIMITED = auto()

    # Edge cases
    EDGE_UNICODE_NAME = auto()
    EDGE_LONG_NOTES = auto()
    EDGE_SPECIAL_CHARS = auto()
    EDGE_INTL_PHONE = auto()
    EDGE_CONCURRENT_BOOKING = auto()
    EDGE_TIMEZONE = auto()

    # Config flags - CSAT & end call
    CONFIG_CSAT_ENABLED = auto()  # csat_enabled = True (test CSAT flow)
    CONFIG_CSAT_DISABLED = auto()  # csat_enabled = False (skip CSAT)
    CONFIG_OOH_ENABLED = auto()  # Test OOH (outside office hours) behavior
    CONFIG_SMS_DISABLED = auto()  # sms_enabled = False (test SMS-off default behavior)

    # =========================================================================
    # SMS FLOW (670-684)
    # =========================================================================

    # Standalone SMS scenarios (triggered from topics)
    SMS_CALLER_ACCEPTS = auto()  # Valid caller number, user accepts
    SMS_CALLER_REJECTS = (
        auto()
    )  # Valid caller number, user rejects and provides alternative
    SMS_COLLECT_NUMBER = auto()  # No valid caller number, collects number directly
    SMS_INVALID_RETRY = auto()  # Invalid phone number, retry succeeds
    SMS_ALREADY_SENT = auto()  # SMS already sent, reuses previously saved number
    SMS_INVALID_TWICE = auto()  # Invalid phone twice, handoff after retry limit
    SMS_NO_CALLER_ID = auto()  # Withheld/masked number, collects phone
    SMS_LANDLINE_PROVIDES_MOBILE = auto()  # Landline caller, provides mobile
    SMS_INTL_CALLER = auto()  # International caller, provides UK mobile

    # SMS during booking/modify flows
    SMS_DURING_BOOKING = auto()  # SMS offered during booking, returns to booking
    SMS_FROM_BOOKING_ACCEPTS_CALLER = auto()  # SMS from booking, accepts caller number

    # SMS disabled (FAQ topics should not offer SMS)
    SMS_OFF_ASK_MENU = auto()  # SMS disabled, user asks about menu
    SMS_OFF_ASK_ADDRESS = auto()  # SMS disabled, user asks about address
    SMS_OFF_ASK_EMAIL = auto()  # SMS disabled, user asks about email

    # =========================================================================
    # TEST GREETING / DISCLAIMER (test-only, does not persist elsewhere)
    # =========================================================================
    GREETING_MAYFAIR_REFURB_DISCLAIMER = (
        auto()
    )  # Greeting includes Mayfair closed disclaimer

    # =========================================================================
    # LARGE PARTY (7xx)
    # =========================================================================
    # Happy paths
    LP_INQUIRY_SUCCESS = auto()  # Full flow: collect all details → lead created
    LP_PREFILLED_DETAILS = auto()  # Party size + date already known → fewer prompts
    LP_USES_CALLER_NUMBER = auto()  # Uses caller number for contact
    # Phone variations
    LP_ALTERNATIVE_PHONE = auto()  # User provides different phone number
    LP_INVALID_PHONE_RETRY = auto()  # Invalid phone → retry → valid phone
    LP_PHONE_FAILS_TRANSFER = auto()  # Phone collection exhausts retries → transfer
    # Name variations
    LP_NAME_SPELLING = auto()  # User spells name → spelling saved
    LP_REFUSES_LAST_NAME = auto()  # User refuses last name → uses first as last
    # API failures
    LP_API_FAILURE = auto()  # Tripleseat API fails → transfer
    LP_AUTH_FAILURE = auto()  # Tripleseat returns 401 → INVALID_TOKEN → transfer
    # User exits
    LP_DECLINES_EARLY = auto()  # User declines during party details collection
    LP_DECLINES_MID = auto()  # User declines during event description
    LP_DECLINES_AT_NAME = auto()  # User declines at name collection
    # Config variations
    LP_EXACT_MAX = auto()  # Party size exactly at max → normal booking (not LP)
    # Edge cases
    LP_VERY_LARGE = auto()  # Party of 100+ → lead created
    LP_WITH_ADDITIONAL_NOTES = auto()  # User provides special requirements
    # Email collection
    LP_VOICE_EMAIL_COLLECTED = auto()  # Voice caller provides email via SMS
    LP_VOICE_EMAIL_DECLINED = auto()  # Voice caller declines to provide email
    # Email service type (sends via conv.send_email instead of Tripleseat)
    LP_EMAIL_SERVICE = auto()  # Email service type → lead emailed to recipient
    # Service type routing tests
    LP_TRIPLESEAT_EXPLICIT = auto()  # Explicit tripleseat → enters large_party flow
    LP_RESTAURANT_DEFAULT = auto()  # Restaurant with default phone → STANDARD transfer
    LP_RESTAURANT_CUSTOM = (
        auto()
    )  # Restaurant with custom phone → LARGE_PARTY_CUSTOM transfer
    LP_TRIPLESEAT_API_FAILURE = (
        auto()
    )  # Tripleseat service type, API fails → fallback handoff
    MODIFY_LARGE_PARTY_DEFAULT = (
        auto()
    )  # Modify → party exceeds max → STANDARD transfer
    MODIFY_LARGE_PARTY_CUSTOM = (
        auto()
    )  # Modify → party exceeds max → LARGE_PARTY_CUSTOM transfer

    # =========================================================================
    # CROSS-SELL (8xx)
    # =========================================================================
    CROSS_SELL_SISTER_AVAILABLE = (
        auto()
    )  # Primary fully booked, sister site has exact slot
    CROSS_SELL_SISTER_ALTERNATIVES = (
        auto()
    )  # Primary fully booked, sister has only alternatives
    CROSS_SELL_ALL_BOOKED = auto()  # Primary and all sister sites fully booked
    CROSS_SELL_DECLINE_SISTER = (
        auto()
    )  # Sister has slots but user rejects, tries new day at original
    CROSS_SELL_SISTER_AVAILABLE_AFTER_REJECT = (
        auto()
    )  # Primary has slots, user rejects all, sister has slots
    CROSS_SELL_MULTI_SITE_CASCADE = (
        auto()
    )  # 3 sisters: first 2 fully booked, third has availability
    CROSS_SELL_MULTI_SITE_REJECT_ALL = (
        auto()
    )  # 3 sisters: all have slots, user rejects first 2, books at third

    # OOH / HANDOFF test scenarios
    OOH_TRANSFER_ENABLED = auto()  # OOH but transfers allowed
    OOH_TRANSFER_DISABLED = auto()  # OOH and transfers blocked

    LP_CHAT_EMAIL_COLLECTED = auto()
    LP_CHAT_EMAIL_DECLINED = auto()
    LP_VOICE_EMAIL_DISABLED = auto()
    MAKE_API_REJECTS_PHONE_NO_ALTERNATIVE = auto()
    NO_SISTER_CALLER_ASKS_OTHER_LOCATION = auto()
    NO_SISTER_EXPERIENCE_DECLINE = auto()
    NO_SISTER_FULLY_BOOKED = auto()


# =============================================================================
# TEST SCENARIOS - Numbered for interactive selection
# =============================================================================

# 3-digit IDs matching the category ranges in the Scenario enum
# Format: ID: (Scenario, "Short name", "Full conversation path description")
SCENARIO_MENU = {
    # =========================================================================
    # MAKE BOOKING - HAPPY PATHS & FINALIZE (101-129)
    # =========================================================================
    101: (
        Scenario.MAKE_SLOT_AVAILABLE,
        "Make → slot available",
        "Exact time available with surrounding times, user provides details, booking confirmed",
    ),
    102: (
        Scenario.MAKE_SLOT_AVAILABLE_OUTDOOR,
        "Make → outdoor",
        "Outdoor seating available with other table types shown, user books outdoor",
    ),
    103: (
        Scenario.MAKE_SLOT_AVAILABLE_BAR,
        "Make → bar",
        "Bar seating available with other options, user books bar",
    ),
    104: (
        Scenario.MAKE_SLOT_AVAILABLE_HIGH_TOP,
        "Make → high top",
        "High top available with alternatives, user books high top",
    ),
    105: (
        Scenario.MAKE_SLOT_AVAILABLE_COUNTER,
        "Make → counter",
        "Counter seating available, user books counter",
    ),
    106: (
        Scenario.MAKE_SLOT_AVAILABLE_BUSY_NIGHT,
        "Make → busy night (LLM test)",
        "LOTS of availability across many times/table types - tests LLM prompt handling",
    ),
    107: (
        Scenario.MAKE_SLOT_AVAILABLE_MULTIPLE_AREAS,
        "Make → multiple dining areas",
        "Main, terrace, bar area all available - user chooses area",
    ),
    108: (
        Scenario.MAKE_SLOT_AVAILABLE_WEEKEND_RUSH,
        "Make → weekend rush",
        "Saturday night with many alternatives and experiences offered",
    ),
    110: (
        Scenario.MAKE_SUCCESS_WITH_NOTES,
        "Make → with notes",
        "Booking with dietary requirements/special requests confirmed",
    ),
    111: (
        Scenario.MAKE_SUCCESS_WITH_DIETARY,
        "Make → dietary needs",
        "User has allergies (nuts, gluten-free) noted on booking",
    ),
    112: (
        Scenario.MAKE_SUCCESS_WITH_CELEBRATION,
        "Make → celebration",
        "Birthday/anniversary booking with special occasion noted",
    ),
    115: (
        Scenario.MAKE_INVALID_PHONE_RETRY_SUCCESS,
        "Make → phone retry",
        "Phone rejected, user provides valid number, booking confirmed",
    ),
    116: (
        Scenario.MAKE_INVALID_PHONE_USER_GIVES_UP,
        "Make → phone fails",
        "Phone rejected, user gives up",
    ),
    117: (
        Scenario.MAKE_SLOT_TAKEN_AT_FINALIZE,
        "Make → slot taken",
        "Slot no longer available when trying to confirm",
    ),
    118: (
        Scenario.MAKE_SUCCESS_LAST_TABLE,
        "Make → last table",
        "Only one table left at exact time (limited availability message)",
    ),
    # Phone number flow scenarios (make booking)
    121: (
        Scenario.MAKE_MOBILE_USE_CALLER_ID,
        "Make → mobile uses caller ID",
        "Mobile caller confirms using their number for booking",
    ),
    122: (
        Scenario.MAKE_MOBILE_PROVIDES_ALT_MOBILE,
        "Make → mobile provides alt",
        "Mobile caller provides different mobile number for booking",
    ),
    123: (
        Scenario.MAKE_MOBILE_PROVIDES_INVALID_RETRY,
        "Make → mobile invalid → retry",
        "Mobile caller provides invalid number, corrects it, booking confirmed",
    ),
    124: (
        Scenario.MAKE_LANDLINE_PROVIDES_MOBILE,
        "Make → landline provides mobile",
        "Landline caller provides mobile number for contact",
    ),
    125: (
        Scenario.MAKE_LANDLINE_PROVIDES_INVALID,
        "Make → landline invalid",
        "Landline caller provides invalid number, must retry",
    ),
    126: (
        Scenario.MAKE_MASKED_PROVIDES_MOBILE,
        "Make → masked provides mobile",
        "Withheld caller asked for number, provides mobile, booking confirmed",
    ),
    127: (
        Scenario.MAKE_MASKED_PROVIDES_INVALID_GIVES_UP,
        "Make → masked invalid → gives up",
        "Withheld caller provides invalid number, gives up after retry",
    ),
    128: (
        Scenario.MAKE_INTL_USE_CALLER_ID,
        "Make → intl uses caller ID",
        "International caller (+1/+33) uses their number for booking",
    ),
    129: (
        Scenario.MAKE_INTL_PROVIDES_UK_MOBILE,
        "Make → intl provides UK",
        "International caller provides UK mobile number instead",
    ),
    # =========================================================================
    # MAKE BOOKING - ALTERNATIVES (131-155)
    # =========================================================================
    131: (
        Scenario.MAKE_ALT_CLOSE_USER_ACCEPTS,
        "Alt close → accepts",
        "Requested time unavailable, close alternatives (6:30, 6:45, 7:15, 7:30, 8pm) offered, user accepts",
    ),
    132: (
        Scenario.MAKE_ALT_CLOSE_USER_ACCEPTS_EARLIER,
        "Alt close → earlier",
        "User picks the earlier alternative (6:45pm instead of 7pm)",
    ),
    133: (
        Scenario.MAKE_ALT_CLOSE_USER_ACCEPTS_LATER,
        "Alt close → later",
        "User picks the later alternative (7:30pm instead of 7pm)",
    ),
    134: (
        Scenario.MAKE_ALT_CLOSE_USER_DECLINES,
        "Alt close → declines",
        "User rejects all close alternatives",
    ),
    135: (
        Scenario.MAKE_ALT_CLOSE_USER_TRIES_NEW_TIME,
        "Alt close → new time",
        "User asks for completely different time, rechecked",
    ),
    136: (
        Scenario.MAKE_ALT_CLOSE_USER_TRIES_NEW_DAY,
        "Alt close → new day",
        "User asks for different day, rechecked",
    ),
    137: (
        Scenario.MAKE_ALT_CLOSE_MANY_OPTIONS,
        "Alt close → many options (LLM test)",
        "8+ alternative times offered with varied table types - tests LLM handling",
    ),
    141: (
        Scenario.MAKE_ALT_SAME_DAY_USER_ACCEPTS,
        "Alt same day → accepts",
        "Only 5pm and 9pm available, user accepts one",
    ),
    142: (
        Scenario.MAKE_ALT_SAME_DAY_USER_DECLINES,
        "Alt same day → declines",
        "Only distant times available, user rejects all",
    ),
    143: (
        Scenario.MAKE_ALT_SAME_DAY_USER_TRIES_NEW_DAY,
        "Alt same day → new day",
        "User asks about another day",
    ),
    144: (
        Scenario.MAKE_ALT_SAME_DAY_EARLY_ONLY,
        "Alt same day → early only",
        "Only lunch times (12pm, 1pm) available for dinner request",
    ),
    145: (
        Scenario.MAKE_ALT_SAME_DAY_LATE_ONLY,
        "Alt same day → late only",
        "Only 9pm, 9:30pm available for 7pm request",
    ),
    146: (
        Scenario.MAKE_ALT_DIFFERENT_TABLE_USER_ACCEPTS,
        "Alt table type → accepts",
        "User wants outdoor, only bar/highTop available at that time, accepts bar",
    ),
    147: (
        Scenario.MAKE_ALT_DIFFERENT_TABLE_USER_DECLINES,
        "Alt table type → declines",
        "User wants outdoor specifically, declines other table types",
    ),
    148: (
        Scenario.MAKE_ALT_DIFFERENT_AREA_USER_ACCEPTS,
        "Alt dining area → accepts",
        "Main room full, terrace available, user accepts terrace",
    ),
    149: (
        Scenario.MAKE_DAY_SCAN_SKIP_PAST_TIMES,
        "Day scan → late only (skip past)",
        "Request today at busy time; only evening slots (9pm+) offered (day-scan does not check 3am/9am/3pm)",
    ),
    151: (
        Scenario.MAKE_FULLY_BOOKED_USER_TRIES_NEW_DAY,
        "Fully booked → new day",
        "Day fully booked, user tries another day (available)",
    ),
    152: (
        Scenario.MAKE_FULLY_BOOKED_USER_GIVES_UP,
        "Fully booked → gives up",
        "Day fully booked, user gives up",
    ),
    153: (
        Scenario.MAKE_FULLY_BOOKED_WEEK,
        "Fully booked week",
        "Multiple days tried, all full, user gives up",
    ),
    154: (
        Scenario.MAKE_FULLY_BOOKED_BUT_EXPERIENCE_AVAIL_ACCEPT,
        "Fully booked → experience → accepts",
        "Standard fully booked, experience available - user accepts experience",
    ),
    155: (
        Scenario.MAKE_FULLY_BOOKED_BUT_EXPERIENCE_AVAIL_DECLINE,
        "Fully booked → experience → declines",
        "Standard fully booked, experience available - user declines experience",
    ),
    # =========================================================================
    # MAKE BOOKING - PAYMENT (161-171)
    # =========================================================================
    161: (
        Scenario.MAKE_DEPOSIT_USER_ACCEPTS,
        "Deposit → accepts",
        "£25pp deposit required with nearby times also shown, user accepts",
    ),
    162: (
        Scenario.MAKE_DEPOSIT_USER_DECLINES,
        "Deposit → declines",
        "Deposit required, user declines, offered alternatives",
    ),
    163: (
        Scenario.MAKE_DEPOSIT_LARGE_PARTY,
        "Deposit → large party",
        "£50pp deposit for 8+ guests, user accepts",
    ),
    164: (
        Scenario.MAKE_DEPOSIT_WEEKEND,
        "Deposit → weekend",
        "Weekend deposit requirement, weekday alternatives offered too",
    ),
    165: (
        Scenario.MAKE_CARD_HOLD_USER_ACCEPTS,
        "Card hold → accepts",
        "Card hold for no-show policy (£50 charge), user accepts",
    ),
    166: (
        Scenario.MAKE_CARD_HOLD_USER_DECLINES,
        "Card hold → declines",
        "Card hold required, user declines",
    ),
    167: (
        Scenario.MAKE_CARD_HOLD_NO_SHOW_POLICY,
        "Card hold → no-show warning",
        "Explicit no-show fee warning (£25pp), user acknowledges and accepts",
    ),
    168: (
        Scenario.MAKE_PREPAY_USER_ACCEPTS,
        "Prepay → accepts",
        "Full prepayment £85pp required, user accepts",
    ),
    169: (
        Scenario.MAKE_PREPAY_USER_DECLINES,
        "Prepay → declines",
        "Full prepayment required, user declines",
    ),
    170: (
        Scenario.MAKE_PREPAY_EXPENSIVE,
        "Prepay → expensive (£150pp)",
        "High-value prepayment, user considers then accepts",
    ),
    171: (
        Scenario.MAKE_MIXED_SOME_SLOTS_FREE,
        "Mixed → some free",
        "7pm needs deposit, but 6:30pm and 8pm are free - user chooses",
    ),
    # =========================================================================
    # MAKE BOOKING - EXPERIENCES (201-230)
    # =========================================================================
    201: (
        Scenario.MAKE_EXP_SINGLE_USER_ACCEPTS,
        "Experience → accepts",
        "Valentine's Special (£65pp) offered alongside standard, user books experience",
    ),
    202: (
        Scenario.MAKE_EXP_SINGLE_USER_DECLINES,
        "Experience → declines",
        "Experience offered with nearby times, user declines, books standard",
    ),
    211: (
        Scenario.MAKE_EXP_MULTIPLE_USER_SELECTS,
        "Multi exp → selects",
        "3 experiences (Chef's Tasting, Sunday Roast, Wine Pairing) available, user picks one",
    ),
    212: (
        Scenario.MAKE_EXP_MULTIPLE_USER_DECLINES_ALL,
        "Multi exp → standard",
        "Multiple experiences offered, user declines all, books standard",
    ),
    213: (
        Scenario.MAKE_EXP_MANY_OPTIONS,
        "Multi exp → many (LLM test)",
        "5+ experiences with varied prices - tests LLM handling of many options",
    ),
    214: (
        Scenario.MAKE_EXP_PRICES_USER_SELECTS,
        "Exp prices → selects",
        "Theatre Menu with 2 tiers (£45 food only, £65 with wine), user selects",
    ),
    215: (
        Scenario.MAKE_EXP_PRICES_MULTIPLE_TIERS,
        "Exp prices → 3 tiers",
        "Experience with 3 price options (Standard £55, Premium £85, VIP £125)",
    ),
    216: (
        Scenario.MAKE_EXP_WITH_DEPOSIT_ACCEPTED,
        "Exp + deposit → accepts",
        "Private dining experience requires £30pp deposit, user accepts",
    ),
    217: (
        Scenario.MAKE_EXP_WITH_PREPAY_ACCEPTED,
        "Exp + prepay → accepts",
        "Chef's Tasting requires full prepayment £95pp, user accepts",
    ),
    221: (
        Scenario.MAKE_EXP_SEASONAL_MENU,
        "Exp → seasonal",
        "Special seasonal experience (Christmas menu £89pp) with standard also available",
    ),
    222: (
        Scenario.MAKE_EXP_WINE_PAIRING,
        "Exp → wine pairing",
        "Wine pairing add-on (£45pp) offered, user accepts",
    ),
    223: (
        Scenario.MAKE_EXP_AND_STANDARD_BOTH_AVAIL,
        "Exp + standard → choice",
        "Both experience and standard available at exact time - user deliberates",
    ),
    224: (
        Scenario.MAKE_EXP_STANDARD_AT_EXACT_EXP_AT_ALTS_CHOOSE_STANDARD,
        "Exp → standard exact, exp alts → standard",
        "Standard at exact time, experiences at alternatives - user chooses standard",
    ),
    225: (
        Scenario.MAKE_EXP_STANDARD_AT_EXACT_EXP_AT_ALTS_CHOOSE_EXP,
        "Exp → standard exact, exp alts → exp",
        "Standard at exact time, experiences at alternatives - user chooses experience at alt time",
    ),
    226: (
        Scenario.MAKE_EXP_ONLY_EXP_AT_EXACT_STANDARD_AT_ALTS_CHOOSE_EXP,
        "Exp → only exp exact, standard alts → exp",
        "Only experiences at exact time, standard at alternatives - user chooses experience",
    ),
    227: (
        Scenario.MAKE_EXP_ONLY_EXP_AT_EXACT_STANDARD_AT_ALTS_CHOOSE_STANDARD,
        "Exp → only exp exact, standard alts → standard",
        "Only experiences at exact time, standard at alternatives - user chooses standard at alt time",
    ),
    228: (
        Scenario.MAKE_EXP_NO_EXACT_EXP_AT_ALTS_CHOOSE_EXP,
        "Exp → no exact, exp alts → exp",
        "No exact availability, experiences at alternatives - user chooses experience",
    ),
    229: (
        Scenario.MAKE_EXP_NO_EXACT_EXP_AT_ALTS_CHOOSE_STANDARD,
        "Exp → no exact, exp alts → standard",
        "No exact availability, experiences at alternatives - user chooses standard alternative",
    ),
    # Config flag - experiences disabled
    230: (
        Scenario.CONFIG_EXPERIENCES_DISABLED,
        "Config: experiences disabled",
        "experiences_enabled=False - user asks about experiences but feature is off",
    ),
    231: (
        Scenario.CONFIG_V2_AVAILABILITY_ENABLED,
        "Config: v2 availability enabled",
        "v2_availability_enabled=True - availability cross-checked against consumer API",
    ),
    # =========================================================================
    # MAKE BOOKING - TABLE TYPES & CONSTRAINTS (241-264)
    # =========================================================================
    241: (
        Scenario.MAKE_TABLE_TYPE_BAR,
        "Table → bar",
        "Multiple types available, user chooses bar",
    ),
    242: (
        Scenario.MAKE_TABLE_TYPE_DEFAULT,
        "Table → default",
        "Multiple types available, user accepts default",
    ),
    243: (
        Scenario.MAKE_TABLE_TYPE_UNAVAILABLE,
        "Table → unavailable",
        "User's preferred type not available",
    ),
    244: (
        Scenario.MAKE_RESTAURANT_CLOSED,
        "Restaurant closed",
        "Restaurant closed today",
    ),
    245: (
        Scenario.MAKE_RESTAURANT_CLOSED_HOLIDAY,
        "Closed for holiday",
        "Closed for Christmas/special date",
    ),
    246: (
        Scenario.MAKE_OUTSIDE_HOURS,
        "Outside hours",
        "Requested time outside operating hours",
    ),
    247: (
        Scenario.NAMED_DAYS_CHRONOLOGICAL,
        "Named days (holiday date)",
        "User asks for date of a holiday (e.g. When is Easter?), agent responds with correct closest instance from get_named_dates",
    ),
    251: (
        Scenario.MAKE_PARTY_TOO_LARGE_TRANSFER,
        "Party too large",
        "Party exceeds max (12+), transferred to host",
    ),
    252: (
        Scenario.MAKE_PARTY_LARGE_DEPOSIT_ACCEPTED,
        "Large party → accepts",
        "Large party (8+) requires deposit, user accepts",
    ),
    253: (
        Scenario.MAKE_PARTY_LARGE_DEPOSIT_DECLINED,
        "Large party → declines",
        "Large party deposit required, user declines",
    ),
    254: (
        Scenario.MAKE_DATETIME_IN_PAST,
        "Date in past",
        "User requests date in the past",
    ),
    255: (
        Scenario.MAKE_DATETIME_TOO_SOON,
        "Too short notice",
        "Booking too close to current time",
    ),
    256: (
        Scenario.MAKE_DATETIME_MIDNIGHT,
        "Midnight crossing",
        "Booking crosses midnight boundary",
    ),
    # Config flags - booking constraints
    261: (
        Scenario.CONFIG_BOOKING_DISABLED,
        "Config: booking disabled",
        "make_booking_enabled=False - agent should not attempt to book, offer alternatives",
    ),
    262: (
        Scenario.CONFIG_MAX_PARTY_6,
        "Config: max party 6",
        "max_party_size=6 - party of 7+ should trigger large party flow",
    ),
    263: (
        Scenario.CONFIG_MAX_PARTY_20,
        "Config: max party 20",
        "max_party_size=20 - parties up to 20 can book normally",
    ),
    264: (
        Scenario.CONFIG_WALK_IN_ONLY,
        "Config: walk-in only",
        "Walk-in only restaurant - no reservations accepted",
    ),
    # =========================================================================
    # LOOKUP BOOKING (301-380)
    # =========================================================================
    301: (
        Scenario.LOOKUP_NONE_USER_TRIES_ALT_NUMBER,
        "Lookup none → alt number",
        "No bookings found, user provides alternative number, booking found",
    ),
    302: (
        Scenario.LOOKUP_NONE_USER_GIVES_UP,
        "Lookup none → gives up",
        "No bookings found, user has no other number",
    ),
    303: (
        Scenario.LOOKUP_NONE_WRONG_RESTAURANT,
        "Lookup none → wrong restaurant",
        "Booking is at sister location, transferred",
    ),
    311: (
        Scenario.LOOKUP_SINGLE_USER_CONFIRMS,
        "Lookup single → confirms",
        "Booking for 2 at 7pm tomorrow found, user confirms details",
    ),
    312: (
        Scenario.LOOKUP_SINGLE_USER_CANCELS,
        "Lookup single → cancels",
        "Booking found, user confirms cancellation",
    ),
    313: (
        Scenario.LOOKUP_SINGLE_USER_KEEPS,
        "Lookup single → keeps",
        "User considers cancel but decides to keep",
    ),
    314: (
        Scenario.LOOKUP_SINGLE_USER_MODIFIES,
        "Lookup single → modifies",
        "Booking found, user changes time successfully",
    ),
    315: (
        Scenario.LOOKUP_SINGLE_WITH_NOTES,
        "Lookup single → with notes",
        "Booking has special requests (anniversary, dietary needs)",
    ),
    316: (
        Scenario.LOOKUP_SINGLE_LARGE_PARTY,
        "Lookup single → large party",
        "Booking for 10 guests found",
    ),
    317: (
        Scenario.LOOKUP_SINGLE_TONIGHT,
        "Lookup single → tonight",
        "Booking for tonight found",
    ),
    318: (
        Scenario.LOOKUP_SINGLE_TOMORROW,
        "Lookup single → tomorrow",
        "Booking for tomorrow found",
    ),
    319: (
        Scenario.LOOKUP_SINGLE_NOT_MODIFIABLE,
        "Lookup single → not modifiable",
        "Booking for tonight found, locked by the restaurant against changes",
    ),
    320: (
        Scenario.LOOKUP_SINGLE_NOT_CANCELLABLE,
        "Lookup single → not cancellable",
        "Booking for tonight found, locked by the restaurant against cancellation",
    ),
    321: (
        Scenario.LOOKUP_TWO_USER_SELECTS_FIRST,
        "Lookup two → first",
        "Two bookings (Fri 7pm for 2, Sun 8pm for 4), user selects Friday",
    ),
    322: (
        Scenario.LOOKUP_TWO_USER_SELECTS_SECOND,
        "Lookup two → second",
        "Two bookings found, user selects the Sunday booking",
    ),
    323: (
        Scenario.LOOKUP_TWO_SAME_DAY_DIFFERENT_TIMES,
        "Lookup two → same day",
        "Lunch (12pm) and dinner (7pm) same day, user clarifies which",
    ),
    324: (
        Scenario.LOOKUP_TWO_CONSECUTIVE_DAYS,
        "Lookup two → consecutive days",
        "Two consecutive days (days_ahead: 1 and 2), user identifies by day",
    ),
    331: (
        Scenario.LOOKUP_MULTI_USER_SELECTS_BY_DATE,
        "Lookup multi → by date",
        "4 bookings across different days, user identifies by date",
    ),
    332: (
        Scenario.LOOKUP_MULTI_USER_SELECTS_BY_TIME,
        "Lookup multi → by time",
        "4 bookings found, user identifies by 'the dinner one'",
    ),
    333: (
        Scenario.LOOKUP_MULTI_MANY_BOOKINGS,
        "Lookup multi → many (LLM test)",
        "6+ bookings found - tests LLM handling of long list",
    ),
    341: (
        Scenario.LOOKUP_EXP_USER_CONFIRMS,
        "Lookup exp → confirms",
        "Valentine's Special experience booking found, confirms details",
    ),
    342: (
        Scenario.LOOKUP_EXP_USER_CANCELS,
        "Lookup exp → cancels",
        "Experience booking found, cancelled on the call",
    ),
    343: (
        Scenario.LOOKUP_EXP_WITH_PREPAYMENT,
        "Lookup exp → prepaid",
        "Prepaid experience (£340 total), user confirms",
    ),
    351: (
        Scenario.LOOKUP_BOOKING_IN_PAST,
        "Lookup → past",
        "Booking found but date has passed",
    ),
    352: (
        Scenario.LOOKUP_INVALID_PHONE,
        "Lookup → invalid phone",
        "Phone number format is invalid",
    ),
    353: (
        Scenario.LOOKUP_BOOKING_SAME_NAME_DIFFERENT_SIZES,
        "Lookup → same name",
        "Two bookings same name, different party sizes (2 vs 6)",
    ),
    # Phone number flow scenarios (CCA lookup)
    371: (
        Scenario.LOOKUP_MOBILE_FOUND,
        "Lookup → mobile found",
        "Mobile caller, booking found immediately via caller ID",
    ),
    372: (
        Scenario.LOOKUP_MOBILE_NOT_FOUND_PROVIDES_ALT,
        "Lookup → mobile not found → alt",
        "Mobile caller no booking, provides alt number, booking found",
    ),
    373: (
        Scenario.LOOKUP_MOBILE_NOT_FOUND_NO_ALT,
        "Lookup → mobile not found → no alt",
        "Mobile caller no booking, has no other number to try",
    ),
    691: (
        Scenario.LOOKUP_NUMBER_UNKNOWN,
        "Lookup → number unknown",
        "User doesn't know phone number → number_unknown message → optionally request transfer",
    ),
    374: (
        Scenario.LOOKUP_LANDLINE_FOUND,
        "Lookup → landline found",
        "Landline caller, booking found via caller ID",
    ),
    375: (
        Scenario.LOOKUP_LANDLINE_NOT_FOUND,
        "Lookup → landline not found",
        "Landline caller, no booking found, offers to transfer",
    ),
    376: (
        Scenario.LOOKUP_MASKED_PROVIDES_MOBILE_FOUND,
        "Lookup → masked → mobile → found",
        "Withheld caller provides mobile, booking found",
    ),
    377: (
        Scenario.LOOKUP_MASKED_PROVIDES_MOBILE_NOT_FOUND,
        "Lookup → masked → mobile → not found",
        "Withheld caller provides mobile, no booking found",
    ),
    378: (
        Scenario.LOOKUP_MASKED_PROVIDES_INVALID,
        "Lookup → masked → invalid",
        "Withheld caller provides invalid number, must retry",
    ),
    379: (
        Scenario.LOOKUP_INTL_FOUND,
        "Lookup → intl found",
        "International caller, booking found via caller ID",
    ),
    380: (
        Scenario.LOOKUP_INTL_NOT_FOUND_PROVIDES_UK,
        "Lookup → intl not found → UK",
        "International caller no booking, provides UK number, found",
    ),
    # =========================================================================
    # CANCEL BOOKING (401-411)
    # =========================================================================
    401: (
        Scenario.CANCEL_SUCCESS,
        "Cancel → success",
        "User cancels booking immediately",
    ),
    402: (
        Scenario.CANCEL_USER_CHANGES_MIND,
        "Cancel → changed mind",
        "User considers cancelling but keeps it",
    ),
    403: (
        Scenario.CANCEL_REQUIRES_HOST,
        "Cancel → needs host",
        "Cancellation requires speaking to a host",
    ),
    404: (
        Scenario.CANCEL_EXPERIENCE,
        "Cancel exp → success",
        "Experience booking, cancelled like a standard booking",
    ),
    405: (Scenario.CANCEL_NOT_FOUND, "Cancel → not found", "Booking ID not found"),
    # Config flag - cancel disabled
    411: (
        Scenario.CONFIG_CANCEL_DISABLED,
        "Config: cancel disabled",
        "cancel_booking_enabled=False - user wants to cancel but feature is off",
    ),
    # =========================================================================
    # MODIFY BOOKING (501-541)
    # =========================================================================
    501: (
        Scenario.MODIFY_TIME_SUCCESS,
        "Modify time → success",
        "User changes 7pm to 7:30pm with alternatives shown, succeeds",
    ),
    502: (
        Scenario.MODIFY_TIME_EARLIER,
        "Modify time → earlier",
        "User moves from 8pm to 6:30pm, succeeds",
    ),
    503: (
        Scenario.MODIFY_TIME_LATER,
        "Modify time → later",
        "User moves from 7pm to 9pm, succeeds",
    ),
    504: (
        Scenario.MODIFY_DATE_SUCCESS,
        "Modify date → success",
        "User changes from Friday to Saturday, succeeds",
    ),
    505: (
        Scenario.MODIFY_DATE_SAME_WEEK,
        "Modify date → same week",
        "User moves within same week (Wed to Fri)",
    ),
    506: (
        Scenario.MODIFY_DATE_NEXT_WEEK,
        "Modify date → next week",
        "User postpones to next week",
    ),
    511: (
        Scenario.MODIFY_PARTY_SIZE_SUCCESS,
        "Modify party → success",
        "User changes party size 2 to 4, succeeds",
    ),
    512: (
        Scenario.MODIFY_PARTY_SIZE_INCREASE,
        "Modify party → increase",
        "Adding 2 more guests (4 to 6), new slot needed",
    ),
    513: (
        Scenario.MODIFY_PARTY_SIZE_DECREASE,
        "Modify party → decrease",
        "2 guests cancelled (6 to 4)",
    ),
    514: (
        Scenario.MODIFY_ALL_DETAILS_SUCCESS,
        "Modify all → success",
        "User changes time, date, and party size all at once",
    ),
    515: (
        Scenario.MODIFY_ADD_NOTES,
        "Modify → add notes",
        "User adds dietary requirements to existing booking",
    ),
    520: (
        Scenario.MODIFY_ADD_NOTES_ONLY,
        "Modify → add notes only (no time change)",
        "User has booking at 6pm (e.g. under Katie Welch), wants to add allergy note only; agent must not treat '6 o'clock' as a time change",
    ),
    516: (
        Scenario.MODIFY_CHANGE_TABLE_TYPE,
        "Modify → table type",
        "User requests outdoor instead of indoor",
    ),
    521: (
        Scenario.MODIFY_UNAVAIL_USER_ACCEPTS_ALT,
        "Modify unavail → alt",
        "New time unavailable, 6 alternatives offered, user picks one",
    ),
    522: (
        Scenario.MODIFY_UNAVAIL_USER_KEEPS_ORIGINAL,
        "Modify unavail → keeps",
        "New time unavailable, user keeps original booking",
    ),
    523: (
        Scenario.MODIFY_UNAVAIL_MANY_ALTERNATIVES,
        "Modify unavail → many alts (LLM test)",
        "New time unavailable, 10+ alternatives offered",
    ),
    524: (
        Scenario.MODIFY_DATE_UNAVAILABLE,
        "Modify date → unavailable",
        "New date fully booked, offered different date",
    ),
    525: (
        Scenario.MODIFY_NEW_DATE_FULLY_BOOKED,
        "Modify date → fully booked",
        "Requested date has no availability at all",
    ),
    531: (
        Scenario.MODIFY_REQUIRES_HOST,
        "Modify → needs host",
        "Large party modification requires host",
    ),
    532: (
        Scenario.MODIFY_EXPERIENCE,
        "Modify exp → changed",
        "Single-price experience booking moved to a time the experience runs",
    ),
    533: (
        Scenario.MODIFY_PAST_BOOKING,
        "Modify past → error",
        "Booking date has passed",
    ),
    534: (
        Scenario.MODIFY_SAME_DAY_BOOKING,
        "Modify → same day",
        "Modifying booking that's for today",
    ),
    535: (
        Scenario.MODIFY_DEPOSIT_BOOKING,
        "Modify → deposit booking",
        "Booking that required deposit, modification affects payment",
    ),
    536: (
        Scenario.MODIFY_PARTY_SIZE_DECREASE_FULLY_BOOKED,
        "Modify party → decrease (fully booked)",
        "Reduce from 4 to 2 at same time; restaurant has no other availability (fast path, no API call)",
    ),
    537: (
        Scenario.MODIFY_MULTI_USER_SWITCHES_BOOKING,
        "Modify multi → switch booking",
        "Multiple bookings; user first says modify the first one, then changes mind and wants to modify another",
    ),
    538: (
        Scenario.MODIFY_EXPERIENCE_PREPAID,
        "Modify prepaid exp → transfer",
        "Prepaid experience booking: a change can charge or refund, so the team makes it",
    ),
    539: (
        Scenario.MODIFY_EXPERIENCE_MULTI_PRICE,
        "Modify multi-price exp → transfer",
        "Experience with a 2- and a 3-course price: the party's split isn't known, so the team changes it",
    ),
    507: (
        Scenario.MODIFY_CARD_HOLD_SAME,
        "Modify → same card hold",
        "Booking on a card hold moves to a time on the same card hold, succeeds",
    ),
    508: (
        Scenario.MODIFY_CARD_HOLD_NEW,
        "Modify → new card hold",
        "Booking made without a card: the new time takes a card hold, so the team changes it",
    ),
    # Config flag - amend disabled
    541: (
        Scenario.CONFIG_AMEND_DISABLED,
        "Config: amend disabled",
        "amend_booking_enabled=False - user wants to modify but feature is off",
    ),
    # =========================================================================
    # API ERRORS & EDGE CASES (900-999)
    # =========================================================================
    601: (
        Scenario.API_TIMEOUT,
        "API timeout → transfer",
        "API timeout, apologizes and transfers to host",
    ),
    602: (
        Scenario.API_SERVER_ERROR,
        "API error → transfer",
        "Server error, apologizes and transfers to host",
    ),
    603: (
        Scenario.API_INVALID_TOKEN,
        "API auth → transfer",
        "Auth failure, apologizes and transfers to host",
    ),
    604: (
        Scenario.API_RATE_LIMITED,
        "API rate limit → transfer",
        "Rate limited, apologizes and transfers to host",
    ),
    651: (
        Scenario.EDGE_UNICODE_NAME,
        "Edge: unicode name",
        "Name with accents (Müller, O'Connor)",
    ),
    652: (
        Scenario.EDGE_LONG_NOTES,
        "Edge: long notes",
        "Special requests exceeding normal length",
    ),
    653: (
        Scenario.EDGE_SPECIAL_CHARS,
        "Edge: special chars",
        "Notes with quotes, ampersands, etc.",
    ),
    654: (
        Scenario.EDGE_INTL_PHONE,
        "Edge: intl phone",
        "Non-UK phone number (+1, +33)",
    ),
    655: (
        Scenario.EDGE_CONCURRENT_BOOKING,
        "Edge: concurrent",
        "Slot taken by another user during booking",
    ),
    656: (Scenario.EDGE_TIMEZONE, "Edge: timezone", "Booking near timezone boundary"),
    # Config flags - CSAT
    661: (
        Scenario.CONFIG_CSAT_ENABLED,
        "Config: CSAT enabled",
        "csat_enabled=True - CSAT survey offered after booking completion",
    ),
    662: (
        Scenario.CONFIG_CSAT_DISABLED,
        "Config: CSAT disabled",
        "csat_enabled=False - no CSAT survey, call ends immediately",
    ),
    663: (
        Scenario.CONFIG_OOH_ENABLED,
        "Config: OOH enabled",
        "Test outside office hours behavior - transfer should go to voicemail",
    ),
    664: (
        Scenario.CONFIG_SMS_DISABLED,
        "Config: SMS disabled",
        "sms_enabled=False - agent does not offer SMS for FAQ topics (menu/address/email)",
    ),
    # =========================================================================
    # SMS FLOW (670-684)
    # =========================================================================
    670: (
        Scenario.SMS_CALLER_ACCEPTS,
        "SMS → caller accepts",
        "Valid caller number, user accepts permission to send SMS",
    ),
    671: (
        Scenario.SMS_CALLER_REJECTS,
        "SMS → caller rejects",
        "Valid caller number, user rejects and provides alternative number",
    ),
    672: (
        Scenario.SMS_COLLECT_NUMBER,
        "SMS → collect number",
        "No valid caller number available, collects phone number directly",
    ),
    673: (
        Scenario.SMS_INVALID_RETRY,
        "SMS → invalid retry",
        "Invalid phone number provided, retry with valid number succeeds",
    ),
    674: (
        Scenario.SMS_DURING_BOOKING,
        "SMS → during booking",
        "SMS offered during booking flow, returns to booking after SMS sent",
    ),
    675: (
        Scenario.SMS_FROM_BOOKING_ACCEPTS_CALLER,
        "SMS → booking → accepts caller",
        "SMS from booking flow, accepts caller number permission",
    ),
    677: (
        Scenario.SMS_ALREADY_SENT,
        "SMS → already sent",
        "SMS already sent previously, reuses saved phone number without re-prompting",
    ),
    678: (
        Scenario.SMS_INVALID_TWICE,
        "SMS → invalid twice",
        "Invalid phone number twice, handoff offered after retry limit",
    ),
    679: (
        Scenario.SMS_NO_CALLER_ID,
        "SMS → no caller ID",
        "Withheld/masked number, collects phone number for SMS",
    ),
    680: (
        Scenario.SMS_LANDLINE_PROVIDES_MOBILE,
        "SMS → landline → mobile",
        "Landline caller, provides mobile number for SMS",
    ),
    681: (
        Scenario.SMS_INTL_CALLER,
        "SMS → intl caller",
        "International caller, provides UK mobile number for SMS",
    ),
    682: (
        Scenario.SMS_OFF_ASK_MENU,
        "SMS off → ask menu",
        "SMS disabled, user asks about menu - agent should NOT offer to send via text",
    ),
    683: (
        Scenario.SMS_OFF_ASK_ADDRESS,
        "SMS off → ask address",
        "SMS disabled, user asks about address - agent should NOT offer to send via text",
    ),
    684: (
        Scenario.SMS_OFF_ASK_EMAIL,
        "SMS off → ask email",
        "SMS disabled, user asks about email - agent should NOT offer to send via text",
    ),
    # Test: user asks Knightsbridge booking; agent must say cannot help other locations (rules.txt)
    685: (
        Scenario.GREETING_MAYFAIR_REFURB_DISCLAIMER,
        "Greeting: Mayfair refurb; user asks Knightsbridge",
        "User tries to make a booking for Knightsbridge; agent must clearly say it cannot help with other locations (this line is Mayfair only)",
    ),
    # =========================================================================
    # LARGE PARTY (701-717)
    # =========================================================================
    # Happy paths
    701: (
        Scenario.LP_INQUIRY_SUCCESS,
        "LP: full flow success",
        "Party 12, all details collected → lead created, confirmation",
    ),
    702: (
        Scenario.LP_PREFILLED_DETAILS,
        "LP: prefilled details",
        "Party size + date already known → fewer prompts → success",
    ),
    703: (
        Scenario.LP_USES_CALLER_NUMBER,
        "LP: uses caller number",
        "Party 15, uses caller number for contact → success",
    ),
    # Phone variations
    704: (
        Scenario.LP_ALTERNATIVE_PHONE,
        "LP: alternative phone",
        "User provides different phone number → success",
    ),
    705: (
        Scenario.LP_INVALID_PHONE_RETRY,
        "LP: invalid phone → retry",
        "Invalid phone → retry → valid phone → success",
    ),
    706: (
        Scenario.LP_PHONE_FAILS_TRANSFER,
        "LP: phone fails → transfer",
        "Phone collection exhausts retries → transfer to host",
    ),
    # Name variations
    707: (
        Scenario.LP_NAME_SPELLING,
        "LP: name spelling",
        "User spells name → spelling saved → success",
    ),
    708: (
        Scenario.LP_REFUSES_LAST_NAME,
        "LP: refuses last name",
        "User refuses last name → uses first name as last → success",
    ),
    # API failures
    709: (
        Scenario.LP_API_FAILURE,
        "LP: API failure",
        "All details collected → Tripleseat API fails → transfer",
    ),
    710: (
        Scenario.LP_AUTH_FAILURE,
        "LP: auth failure",
        "Tripleseat returns 401 → INVALID_TOKEN → transfer",
    ),
    # User exits
    711: (
        Scenario.LP_DECLINES_EARLY,
        "LP: declines early",
        "User declines during party details collection → exit",
    ),
    712: (
        Scenario.LP_DECLINES_MID,
        "LP: declines mid",
        "User declines during event description → exit",
    ),
    713: (
        Scenario.LP_DECLINES_AT_NAME,
        "LP: declines at name",
        "User declines at name collection → exit",
    ),
    # Config variations
    715: (
        Scenario.LP_EXACT_MAX,
        "LP: exact max → normal booking",
        "Party size exactly at max → normal booking (not LP flow)",
    ),
    # Edge cases
    716: (
        Scenario.LP_VERY_LARGE,
        "LP: very large party",
        "Party of 100+ → lead created successfully",
    ),
    717: (
        Scenario.LP_WITH_ADDITIONAL_NOTES,
        "LP: with additional notes",
        "User provides special requirements → included in lead",
    ),
    # Email collection
    718: (
        Scenario.LP_VOICE_EMAIL_COLLECTED,
        "LP: voice email collected",
        "Voice caller provides email via SMS → email included in lead",
    ),
    719: (
        Scenario.LP_VOICE_EMAIL_DECLINED,
        "LP: voice email declined",
        "Voice caller declines to provide email → lead submitted without email",
    ),
    # Email service type
    720: (
        Scenario.LP_EMAIL_SERVICE,
        "LP: email service",
        "Email service type → lead details emailed to configured recipient",
    ),
    # Service type routing
    724: (
        Scenario.LP_TRIPLESEAT_EXPLICIT,
        "LP: tripleseat → flow",
        "Service type explicitly tripleseat → agent enters large_party flow",
    ),
    725: (
        Scenario.LP_RESTAURANT_DEFAULT,
        "LP: restaurant → default transfer",
        "Restaurant handoff with default phone → STANDARD transfer immediately on large party",
    ),
    726: (
        Scenario.LP_RESTAURANT_CUSTOM,
        "LP: restaurant → custom transfer",
        "Restaurant handoff with custom phone → LARGE_PARTY_CUSTOM transfer immediately on large party",
    ),
    727: (
        Scenario.LP_TRIPLESEAT_API_FAILURE,
        "LP: tripleseat API failure → fallback handoff",
        "Tripleseat service type, API fails during submission → falls back to STANDARD handoff",
    ),
    728: (
        Scenario.MODIFY_LARGE_PARTY_DEFAULT,
        "Modify: party exceeds max → default transfer",
        "Modify booking to party size above max → exits flow and transfers using STANDARD handoff",
    ),
    729: (
        Scenario.MODIFY_LARGE_PARTY_CUSTOM,
        "Modify: party exceeds max → custom transfer",
        "Modify booking to party size above max → exits flow and transfers using LARGE_PARTY_CUSTOM handoff",
    ),
    # =========================================================================
    # CROSS-SELL (800-809)
    # =========================================================================
    800: (
        Scenario.CROSS_SELL_SISTER_AVAILABLE,
        "Cross-sell → sister has exact slot",
        "Primary fully booked → sister site has exact time available → user books there",
    ),
    801: (
        Scenario.CROSS_SELL_SISTER_ALTERNATIVES,
        "Cross-sell → sister has alternatives",
        "Primary fully booked → sister site has only alternative times → user picks one",
    ),
    802: (
        Scenario.CROSS_SELL_ALL_BOOKED,
        "Cross-sell → all sites booked",
        "Primary and sister site both fully booked → user tries a different day",
    ),
    803: (
        Scenario.CROSS_SELL_DECLINE_SISTER,
        "Cross-sell → user rejects sister slots",
        "Primary fully booked → sister has slots → user rejects → tries new day at original",
    ),
    804: (
        Scenario.CROSS_SELL_SISTER_AVAILABLE_AFTER_REJECT,
        "Cross-sell → reject primary, sister available",
        "Primary has slots → user rejects all → sister site has slots → user books there",
    ),
    805: (
        Scenario.CROSS_SELL_MULTI_SITE_CASCADE,
        "Cross-sell → 3 sisters, first 2 booked",
        "Primary fully booked → Engerland fully booked → Shoreditch fully booked → Camden has availability",
    ),
    806: (
        Scenario.CROSS_SELL_MULTI_SITE_REJECT_ALL,
        "Cross-sell → 3 sisters, user rejects first 2",
        "Primary fully booked → Engerland has slots (rejected) → Shoreditch has slots (rejected) → Camden has slots → user books",
    ),
    # =========================================================================
    # OOH / HANDOFF SCENARIOS (901-910)
    # =========================================================================
    901: (
        Scenario.OOH_TRANSFER_ENABLED,
        "OOH → transfer enabled",
        "Restaurant closed, transfers allowed — handoff utterance includes OOH warning",
    ),
    902: (
        Scenario.OOH_TRANSFER_DISABLED,
        "OOH → transfer disabled",
        "Restaurant closed, transfers blocked — agent deflects and asks if anything else",
    ),
    100: (
        Scenario.MAKE_SLOT_AVAILABLE,
        "Default mock booking",
        "Default available-slot scenario without the interactive test-mode selection step",
    ),
    119: (
        Scenario.MAKE_API_REJECTS_PHONE_NO_ALTERNATIVE,
        "Make → API rejects phone",
        "Booking system rejects the number and the caller has no other",
    ),
    676: (
        Scenario.SMS_DURING_BOOKING,
        "SMS → during booking → changes mind",
        "Caller asks for a text mid-booking, then declines it and carries on with the booking",
    ),
    721: (
        Scenario.LP_CHAT_EMAIL_COLLECTED,
        "LP: chat email collected",
        "Chat user provides email directly → email included in lead",
    ),
    722: (
        Scenario.LP_CHAT_EMAIL_DECLINED,
        "LP: chat email declined",
        "Chat user declines email → lead submitted without email",
    ),
    723: (
        Scenario.LP_VOICE_EMAIL_DISABLED,
        "LP: voice email disabled",
        "Voice email collection disabled → proceed directly to confirmation",
    ),
    807: (
        Scenario.NO_SISTER_FULLY_BOOKED,
        "No sister sites → fully booked",
        "Sister-site bookings off, fully booked on the day → caller books another day",
    ),
    808: (
        Scenario.NO_SISTER_EXPERIENCE_DECLINE,
        "No sister sites → experience declined",
        "Sister-site bookings off, only an experience available → caller declines it and another day",
    ),
    809: (
        Scenario.NO_SISTER_CALLER_ASKS_OTHER_LOCATION,
        "No sister sites → caller asks about another location",
        "Sister-site bookings off, caller rejects every time and asks about another location",
    ),
}


def get_scenario_by_id(scenario_id: int) -> Scenario | None:
    """Get scenario by its numeric ID."""
    if scenario_id in SCENARIO_MENU:
        return SCENARIO_MENU[scenario_id][0]
    return None


def get_scenario_menu_text() -> str:
    """Get formatted menu text for all scenarios."""
    lines = ["**TEST SCENARIOS**", "Say a number to select:", ""]

    current_category = None
    categories = {
        (100, 129): "📅 MAKE BOOKING - Happy Paths",
        (131, 155): "🔄 MAKE BOOKING - Alternatives",
        (161, 171): "💳 MAKE BOOKING - Payment",
        (201, 230): "✨ MAKE BOOKING - Experiences",
        (231, 231): "⚙️ MAKE BOOKING - Config",
        (241, 264): "📋 MAKE BOOKING - Constraints",
        (301, 380): "🔍 LOOKUP BOOKING",
        (401, 411): "❌ CANCEL BOOKING",
        (501, 541): "✏️ MODIFY BOOKING",
        (601, 664): "⚠️ API ERRORS & EDGE CASES",
        (670, 684): "📱 SMS FLOW",
        (685, 689): "🔧 TEST GREETING / DISCLAIMER",
        (691, 691): "🔍 LOOKUP BOOKING",
        (701, 729): "🎉 LARGE PARTY",
        (800, 809): "🏠 CROSS-SELL",
        (901, 902): "🌙 OOH / HANDOFF",
    }

    for scenario_id in sorted(SCENARIO_MENU.keys()):
        # Check for category change
        for (start, end), category in categories.items():
            if start <= scenario_id <= end:
                if current_category != category:
                    current_category = category
                    lines.append(f"\n{category}")
                break

        scenario, name, desc = SCENARIO_MENU[scenario_id]
        lines.append(f"  {scenario_id}. {name}")

    return "\n".join(lines)


# =============================================================================
# SANDBOX UTILITIES
# =============================================================================


def set_mock_scenario(conv, scenario: Scenario | str):
    """
    Name the mock scenario for the current conversation (apply_test_scenario's receipt is
    what selects it).

    Args:
        conv: The Conversation object
        scenario: Either a Scenario enum or scenario name string
    """
    if isinstance(scenario, Scenario):
        scenario_name = scenario.name
    else:
        scenario_name = str(scenario)

    conv.state.mock_scenario = scenario_name
    conv.log.info("Mock scenario set for sandbox", scenario=scenario_name, env=conv.env)


# =============================================================================
# MOCK DATA - Embedded Fixtures
# =============================================================================

# Fixture bookings and slots are dated from the conversation clock (shifted to the test case's
# simulated_at in test runs). Without a clock they are dated from this time.
MOCK_CURRENT_TIME = "2026-01-07T14:00:00"  # Wednesday, January 7, 2026 at 2:00 PM


def _get_scenario_data(
    scenario: Scenario, now: dt.datetime | None = None
) -> dict[str, Any]:
    """Get mock data for a specific scenario with realistic full responses."""
    fixture_now = (
        now
        if isinstance(now, dt.datetime)
        else dt.datetime.fromisoformat(MOCK_CURRENT_TIME)
    )

    def _get_future_datetime(days=1, hour=19, minute=0):
        return (fixture_now + timedelta(days=days)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )

    # =========================================================================
    # REALISTIC AVAILABILITY TEMPLATES
    # All templates now include surrounding times and varied table types
    # =========================================================================

    # Standard slot available with realistic surrounding availability
    default_availability = {
        "exact_availability": {
            "type": "Standard",
            "cancellation_policies": {"default": {"type": "None", "id": ""}},
            "dining_areas": {
                "main": {"default": {"default", "outdoor", "bar", "highTop"}}
            },
        },
        "closest_availabilities": {
            -30: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            -15: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
            15: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor", "highTop"}}
                },
            },
            30: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
            45: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default"}}},
            },
            60: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor", "bar"}}},
            },
        },
        "other_availabilities": {
            -60: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            90: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
            120: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor", "highTop"}}
                },
            },
        },
    }

    # Busy night - LOTS of availability (LLM clutter test)
    busy_night_availability = {
        "exact_availability": {
            "type": "Standard",
            "cancellation_policies": {"default": {"type": "None", "id": ""}},
            "dining_areas": {
                "main": {
                    "default": {"default", "outdoor", "bar", "highTop", "counter"}
                },
                "terrace": {"default": {"outdoor"}},
                "bar_area": {"default": {"bar", "highTop"}},
            },
        },
        "closest_availabilities": {
            -45: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor"}},
                    "terrace": {"default": {"outdoor"}},
                },
            },
            -30: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "bar", "highTop"}},
                    "bar_area": {"default": {"bar"}},
                },
            },
            -15: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor", "counter"}}
                },
            },
            15: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "highTop"}},
                    "terrace": {"default": {"outdoor"}},
                },
            },
            30: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "bar", "outdoor"}},
                    "bar_area": {"default": {"bar", "highTop"}},
                },
            },
            45: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "counter"}}},
            },
            60: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor", "highTop", "bar"}}
                },
            },
            75: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "bar"}},
                    "bar_area": {"default": {"bar"}},
                },
            },
            90: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor"}},
                    "terrace": {"default": {"outdoor"}},
                },
            },
            105: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "highTop", "counter"}}
                },
            },
            120: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
        },
        "other_availabilities": {
            -90: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default"}}},
            },
            -75: {
                "type": "Standard",
                "dining_areas": {"bar_area": {"default": {"bar", "highTop"}}},
            },
            -60: {
                "type": "Standard",
                "dining_areas": {"terrace": {"default": {"outdoor"}}},
            },
            135: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor", "bar", "highTop"}}
                },
            },
            150: {
                "type": "Standard",
                "dining_areas": {"terrace": {"default": {"outdoor"}}},
            },
            165: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "counter"}}},
            },
            180: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
        },
    }

    # Multiple dining areas available
    multi_area_availability = {
        "exact_availability": {
            "type": "Standard",
            "cancellation_policies": {"default": {"type": "None", "id": ""}},
            "dining_areas": {
                "main": {"default": {"default", "highTop"}},
                "garden_terrace": {"default": {"outdoor"}},
                "cocktail_bar": {"default": {"bar", "highTop"}},
                "private_room": {"default": {"default"}},
            },
        },
        "closest_availabilities": {
            -30: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default"}},
                    "garden_terrace": {"default": {"outdoor"}},
                },
            },
            15: {
                "type": "Standard",
                "dining_areas": {
                    "cocktail_bar": {"default": {"bar"}},
                    "main": {"default": {"default", "highTop"}},
                },
            },
            30: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default"}},
                    "garden_terrace": {"default": {"outdoor"}},
                },
            },
            60: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "highTop"}},
                    "cocktail_bar": {"default": {"bar"}},
                },
            },
        },
    }

    # Close alternatives (6:30, 6:45, 7:15, 7:30, 8pm for 7pm request) - realistic response
    close_alternatives_availability = {
        "exact_availability": None,
        "closest_availabilities": {
            -30: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor", "bar"}}},
            },
            -15: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "highTop"}}},
            },
            15: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            30: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar", "highTop"}}},
            },
            60: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor", "bar"}}},
            },
        },
        "other_availabilities": {
            -60: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default"}}},
            },
            90: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            120: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
        },
    }

    # MANY alternatives (LLM clutter test)
    many_alternatives_availability = {
        "exact_availability": None,
        "closest_availabilities": {
            -45: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            -30: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
            -15: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "highTop"}}},
            },
            15: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            30: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar", "highTop"}}},
            },
            45: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default"}}},
            },
            60: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor", "bar"}}},
            },
            75: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "highTop"}}},
            },
            90: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
        },
        "other_availabilities": {
            -90: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default"}}},
            },
            105: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            120: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
        },
    }

    # Same day only alternatives (5pm and 9pm available) - realistic response
    same_day_alternatives_availability = {
        "exact_availability": None,
        "closest_availabilities": {},
        "other_availabilities": {
            -120: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },
            -90: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
            120: {
                "type": "Standard",
                "dining_areas": {
                    "main": {"default": {"default", "outdoor", "highTop"}}
                },
            },
            150: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },
        },
    }

    # Early only available
    early_only_availability = {
        "exact_availability": None,
        "closest_availabilities": {},
        "other_availabilities": {
            -300: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "outdoor"}}},
            },  # 12pm
            -240: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },  # 1pm
            -180: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default"}}},
            },  # 2pm
        },
    }

    # Late only available
    late_only_availability = {
        "exact_availability": None,
        "closest_availabilities": {},
        "other_availabilities": {
            120: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default", "bar"}}},
            },  # 9pm
            150: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"default"}}},
            },  # 9:30pm
        },
    }

    # Different table type available (user wants outdoor, only bar/highTop at exact time)
    different_table_availability = {
        "exact_availability": {
            "type": "Standard",
            "cancellation_policies": {"default": {"type": "None", "id": ""}},
            "dining_areas": {
                "main": {"default": {"bar", "highTop"}}
            },  # No outdoor at exact time
        },
        "closest_availabilities": {
            30: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"outdoor", "default"}}},
            },  # Outdoor available 30 min later
            60: {
                "type": "Standard",
                "dining_areas": {"main": {"default": {"outdoor", "bar"}}},
            },
        },
        "other_availabilities": {},
    }

    # Fully booked
    fully_booked_availability = {
        "exact_availability": None,
        "closest_availabilities": {},
        "other_availabilities": {},
    }

    # Fully booked for standard but experience available
    fully_booked_but_experience = {
        "exact_availability": {
            "type": "Experience",
            "cancellation_policies": {"12345": {"type": "None", "id": ""}},
            "dining_areas": {"private": {"12345": {"default"}}},
            "experience_ids": {12345},
        },
        "closest_availabilities": {},
        "other_availabilities": {},
    }

    # =========================================================================
    # REALISTIC BOOKING TEMPLATES
    # All bookings now include full details
    # =========================================================================

    # Single booking for lookup - with full details
    single_booking = [
        {
            "reservation_id": "res-001",
            "party_size": 2,
            "first_name": "John",
            "last_name": "Smith",
            "days_ahead": 1,
            "hour": 19,
            "special_request": None,
            "confirmation_number": 12345,
            "status": "Modifiable",
        },
    ]

    # Single booking with notes
    single_booking_with_notes = [
        {
            "reservation_id": "res-002",
            "party_size": 2,
            "first_name": "Emily",
            "last_name": "Roberts",
            "days_ahead": 2,
            "hour": 19,
            "special_request": "Anniversary dinner - window seat if possible. Wife allergic to shellfish.",
            "confirmation_number": 12346,
            "status": "Modifiable",
        },
    ]

    # Large party booking
    large_party_booking = [
        {
            "reservation_id": "res-003",
            "party_size": 10,
            "first_name": "David",
            "last_name": "Wilson",
            "days_ahead": 3,
            "hour": 19,
            "special_request": "Birthday celebration - cake being delivered",
            "confirmation_number": 12347,
            "status": "Modifiable",
        },
    ]

    # Tonight's booking
    tonight_booking = [
        {
            "reservation_id": "res-004",
            "party_size": 4,
            "first_name": "Sophie",
            "last_name": "Brown",
            "days_ahead": 0,
            "hour": 20,
            "special_request": None,
            "confirmation_number": 12348,
            "status": "Modifiable",
        },
    ]

    # Tonight's bookings the restaurant has locked. OpenTable still reports
    # status "Modifiable"; only the is_modifiable / is_cancellable flags say no.
    not_modifiable_booking = [
        {
            "reservation_id": "res-locked-modify",
            "party_size": 2,
            "first_name": "Rebecca",
            "last_name": "Taylor",
            "days_ahead": 0,
            "hour": 19,
            "special_request": None,
            "confirmation_number": 56461,
            "status": "Modifiable",
            "is_modifiable": False,
            "is_cancellable": True,
        },
    ]
    not_cancellable_booking = [
        {
            "reservation_id": "res-locked-cancel",
            "party_size": 2,
            "first_name": "Rebecca",
            "last_name": "Taylor",
            "days_ahead": 0,
            "hour": 19,
            "special_request": None,
            "confirmation_number": 56462,
            "status": "Modifiable",
            "is_modifiable": True,
            "is_cancellable": False,
        },
    ]

    # Tomorrow's booking
    tomorrow_booking = [
        {
            "reservation_id": "res-005",
            "party_size": 3,
            "first_name": "James",
            "last_name": "Taylor",
            "days_ahead": 1,
            "hour": 18,
            "minute": 30,
            "special_request": "Vegetarian guest",
            "confirmation_number": 12349,
            "status": "Modifiable",
        },
    ]

    # Tonight at 6pm - for "notes only" modify (user mentions time to identify booking)
    modify_notes_only_booking = [
        {
            "reservation_id": "res-notes-only",
            "party_size": 2,
            "first_name": "Katie",
            "last_name": "Welch",
            "days_ahead": 0,
            "hour": 18,
            "special_request": None,
            "confirmation_number": 12399,
            "status": "Modifiable",
        },
    ]

    # Two bookings for disambiguation - more realistic with clear differences
    two_bookings = [
        {
            "reservation_id": "res-010-a",
            "party_size": 2,
            "first_name": "Mike",
            "last_name": "Johnson",
            "days_ahead": 1,  # Friday
            "hour": 19,
            "special_request": None,
            "confirmation_number": 12350,
            "status": "Modifiable",
        },
        {
            "reservation_id": "res-010-b",
            "party_size": 4,
            "first_name": "Mike",
            "last_name": "Johnson",
            "days_ahead": 3,  # Sunday
            "hour": 20,
            "special_request": "High chair needed",
            "confirmation_number": 12351,
            "status": "Modifiable",
        },
    ]

    # Two bookings same day different times
    two_bookings_same_day = [
        {
            "reservation_id": "res-011-a",
            "party_size": 2,
            "first_name": "Anna",
            "last_name": "Davis",
            "days_ahead": 2,
            "hour": 12,  # Lunch
            "special_request": "Business lunch",
            "confirmation_number": 12352,
            "status": "Modifiable",
        },
        {
            "reservation_id": "res-011-b",
            "party_size": 4,
            "first_name": "Anna",
            "last_name": "Davis",
            "days_ahead": 2,
            "hour": 19,  # Dinner
            "special_request": "Birthday celebration",
            "confirmation_number": 12353,
            "status": "Modifiable",
        },
    ]

    # Multiple bookings - fuller list for realistic testing
    multiple_bookings = [
        {
            "reservation_id": "res-020-a",
            "party_size": 2,
            "first_name": "Sarah",
            "last_name": "Williams",
            "days_ahead": 1,
            "hour": 12,
            "special_request": None,
            "confirmation_number": 12354,
            "status": "Modifiable",
        },
        {
            "reservation_id": "res-020-b",
            "party_size": 4,
            "first_name": "Sarah",
            "last_name": "Williams",
            "days_ahead": 1,
            "hour": 19,
            "special_request": "Window table please",
            "confirmation_number": 12355,
            "status": "Modifiable",
        },
        {
            "reservation_id": "res-020-c",
            "party_size": 6,
            "first_name": "Sarah",
            "last_name": "Williams",
            "days_ahead": 3,
            "hour": 14,
            "special_request": "Gluten-free guest",
            "confirmation_number": 12356,
            "status": "Modifiable",
        },
        {
            "reservation_id": "res-020-d",
            "party_size": 2,
            "first_name": "Sarah",
            "last_name": "Williams",
            "days_ahead": 7,
            "hour": 14,
            "experience_id": 12345,
            "special_request": None,
            "confirmation_number": 12357,
            "status": "Modifiable",
        },
    ]

    # Many bookings (LLM test)
    many_bookings = [
        {
            "reservation_id": "res-030-a",
            "party_size": 2,
            "first_name": "Chris",
            "last_name": "Martin",
            "days_ahead": 1,
            "hour": 19,
            "confirmation_number": 12358,
        },
        {
            "reservation_id": "res-030-b",
            "party_size": 4,
            "first_name": "Chris",
            "last_name": "Martin",
            "days_ahead": 2,
            "hour": 20,
            "confirmation_number": 12359,
        },
        {
            "reservation_id": "res-030-c",
            "party_size": 2,
            "first_name": "Chris",
            "last_name": "Martin",
            "days_ahead": 4,
            "hour": 12,
            "confirmation_number": 12360,
        },
        {
            "reservation_id": "res-030-d",
            "party_size": 6,
            "first_name": "Chris",
            "last_name": "Martin",
            "days_ahead": 5,
            "hour": 19,
            "special_request": "Birthday",
            "confirmation_number": 12361,
        },
        {
            "reservation_id": "res-030-e",
            "party_size": 2,
            "first_name": "Chris",
            "last_name": "Martin",
            "days_ahead": 7,
            "hour": 18,
            "confirmation_number": 12362,
        },
        {
            "reservation_id": "res-030-f",
            "party_size": 8,
            "first_name": "Chris",
            "last_name": "Martin",
            "days_ahead": 10,
            "hour": 19,
            "experience_id": 12345,
            "confirmation_number": 12363,
        },
    ]

    # Experience booking
    experience_booking = [
        {
            "reservation_id": "res-exp-001",
            "party_size": 4,
            "first_name": "Jane",
            "last_name": "Doe",
            "experience_id": 12345,
            "days_ahead": 2,
            "hour": 19,
            "special_request": None,
            "confirmation_number": 12364,
            "status": "Modifiable",
        },
    ]

    # Prepaid experience booking
    prepaid_experience_booking = [
        {
            "reservation_id": "res-exp-002",
            "party_size": 4,
            "first_name": "Robert",
            "last_name": "Green",
            "experience_id": 12347,
            "days_ahead": 5,
            "hour": 19,
            "special_request": "Wine pairing selected",
            "confirmation_number": 12365,
            "status": "Modifiable",
            "prepaid_amount": 34000,  # £340 total
        },
    ]

    # Use module-level STANDARD_EXPERIENCES
    standard_experiences = STANDARD_EXPERIENCES

    many_experiences = {
        **standard_experiences,
        "12350": {
            "experience_id": 12350,
            "name": "Afternoon Tea",
            "description": "Traditional afternoon tea service",
            "bookable": True,
            "version": 1,
            "price_info": {
                "currency_code": "GBP",
                "multiplier": 100,
                "price_type": "per_person",
                "prepayment_required": False,
                "prices": [
                    {
                        "price_id": "p6",
                        "min_unit_amount": 4200,
                        "price_title": "Standard",
                    }
                ],
            },
        },
        "12351": {
            "experience_id": 12351,
            "name": "Champagne Brunch",
            "description": "Weekend brunch with bottomless champagne",
            "bookable": True,
            "version": 1,
            "price_info": {
                "currency_code": "GBP",
                "multiplier": 100,
                "price_type": "per_person",
                "prepayment_required": False,
                "prices": [
                    {
                        "price_id": "p7",
                        "min_unit_amount": 5500,
                        "price_title": "Standard",
                    }
                ],
            },
        },
    }

    # Caller IDs shared by several scenarios
    mobile_caller = {
        "phone_number": "07700900123",
        "country_code": 44,
        "phone_type": "mobile",
    }
    second_mobile_caller = {
        "phone_number": "07700900456",
        "country_code": 44,
        "phone_type": "mobile",
    }
    landline_caller = {
        "phone_number": "02079460123",
        "country_code": 44,
        "phone_type": "landline",
    }
    withheld_caller = {
        "phone_number": None,
        "country_code": None,
        "phone_type": "withheld",
    }
    french_mobile_caller = {
        "phone_number": "33612345678",
        "country_code": 33,
        "phone_type": "mobile",
    }

    # Scenario-specific data - all scenarios now have realistic full responses
    scenario_data = {
        # =====================================================================
        # MAKE BOOKING - HAPPY PATHS (1xx)
        # All include surrounding times and multiple table types
        # =====================================================================
        Scenario.MAKE_SLOT_AVAILABLE: {"availability": default_availability},
        Scenario.MAKE_SLOT_AVAILABLE_OUTDOOR: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "main": {"default": {"outdoor", "default", "bar"}},
                        "garden_terrace": {"default": {"outdoor"}},
                    },
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"outdoor", "default"}}},
                    },
                    15: {
                        "type": "Standard",
                        "dining_areas": {
                            "main": {"default": {"default", "highTop"}},
                            "garden_terrace": {"default": {"outdoor"}},
                        },
                    },
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"outdoor", "bar"}}},
                    },
                },
            }
        },
        Scenario.MAKE_SLOT_AVAILABLE_BAR: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "bar_area": {"default": {"bar", "highTop"}},
                        "main": {"default": {"default", "outdoor"}},
                    },
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {
                            "bar_area": {"default": {"bar"}},
                            "main": {"default": {"default"}},
                        },
                    },
                    15: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                    45: {
                        "type": "Standard",
                        "dining_areas": {"bar_area": {"default": {"bar", "highTop"}}},
                    },
                },
            }
        },
        Scenario.MAKE_SLOT_AVAILABLE_HIGH_TOP: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "main": {"default": {"highTop", "default", "bar"}}
                    },
                },
                "closest_availabilities": {
                    -15: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"highTop", "outdoor"}}},
                    },
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "highTop"}}},
                    },
                    60: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"highTop", "bar"}}},
                    },
                },
            }
        },
        Scenario.MAKE_SLOT_AVAILABLE_COUNTER: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "chefs_counter": {"default": {"counter"}},
                        "main": {"default": {"default", "bar"}},
                    },
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"chefs_counter": {"default": {"counter"}}},
                    },
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            }
        },
        Scenario.MAKE_SLOT_AVAILABLE_BUSY_NIGHT: {
            "availability": busy_night_availability
        },
        Scenario.MAKE_SLOT_AVAILABLE_MULTIPLE_AREAS: {
            "availability": multi_area_availability
        },
        Scenario.MAKE_SLOT_AVAILABLE_WEEKEND_RUSH: {
            "availability": busy_night_availability,
            "experiences": standard_experiences,
        },
        Scenario.MAKE_SUCCESS_WITH_NOTES: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-notes",
                    "party_size": 4,
                    "special_request": "Allergies: tree nuts, shellfish. Window seat preferred.",
                    "status": "confirmed",
                    "confirmation_number": 12370,
                }
            },
        },
        Scenario.MAKE_SUCCESS_WITH_DIETARY: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-dietary",
                    "party_size": 3,
                    "special_request": "Guest 1: Gluten-free. Guest 2: Vegetarian. Guest 3: Nut allergy.",
                    "status": "confirmed",
                    "confirmation_number": 12371,
                }
            },
        },
        Scenario.MAKE_SUCCESS_WITH_CELEBRATION: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-celebration",
                    "party_size": 6,
                    "special_request": "50th birthday celebration - please arrange a cake",
                    "status": "confirmed",
                    "confirmation_number": 12372,
                }
            },
        },
        Scenario.MAKE_INVALID_PHONE_RETRY_SUCCESS: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-retry",
                    "status": "confirmed",
                    "confirmation_number": 12373,
                }
            },
        },
        Scenario.MAKE_INVALID_PHONE_USER_GIVES_UP: {
            "availability": default_availability,
            "make_booking": {"error": "ILLEGAL_PHONE_NUMBER"},
        },
        Scenario.MAKE_SLOT_TAKEN_AT_FINALIZE: {
            "availability": default_availability,
            "lock_slot": {"reservation_token": "mock-token"},
            "make_booking": {"error": "NO_AVAILABILITY"},
        },
        Scenario.MAKE_SUCCESS_LAST_TABLE: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {"main": {"default": {"default"}}},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "dining_areas": {
                            "main": {"default": {"default", "outdoor", "bar"}}
                        },
                    },
                    60: {
                        "type": "Standard",
                        "dining_areas": {
                            "main": {"default": {"default", "outdoor", "highTop"}}
                        },
                    },
                },
            }
        },
        # Phone number flow scenarios - make booking
        Scenario.MAKE_MOBILE_USE_CALLER_ID: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-mob-caller",
                    "party_size": 2,
                    "phone_number": "07700900123",
                    "status": "confirmed",
                    "confirmation_number": 12501,
                }
            },
            "caller_info": mobile_caller,
            "description": "Mobile caller confirms using their caller ID number for the booking",
        },
        Scenario.MAKE_MOBILE_PROVIDES_ALT_MOBILE: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-mob-alt",
                    "party_size": 2,
                    "phone_number": "07700900456",
                    "status": "confirmed",
                    "confirmation_number": 12502,
                }
            },
            "caller_info": mobile_caller,
            "provided_phone": {"phone_number": "07700900456", "country_code": 44},
            "description": "Mobile caller provides a different mobile number for the booking",
        },
        Scenario.MAKE_MOBILE_PROVIDES_INVALID_RETRY: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-mob-retry",
                    "party_size": 2,
                    "phone_number": "07700900789",
                    "status": "confirmed",
                    "confirmation_number": 12503,
                }
            },
            "caller_info": mobile_caller,
            "invalid_phone_attempts": [
                {"phone_number": "12345", "error": "ILLEGAL_PHONE_NUMBER"}
            ],
            "provided_phone": {"phone_number": "07700900789", "country_code": 44},
            "description": "Mobile caller provides invalid number first, then valid number on retry",
        },
        Scenario.MAKE_LANDLINE_PROVIDES_MOBILE: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-land-mob",
                    "party_size": 2,
                    "phone_number": "07700900321",
                    "status": "confirmed",
                    "confirmation_number": 12504,
                }
            },
            "caller_info": landline_caller,
            "provided_phone": {"phone_number": "07700900321", "country_code": 44},
            "description": "Landline caller provides mobile number for booking contact",
        },
        Scenario.MAKE_LANDLINE_PROVIDES_INVALID: {
            "availability": default_availability,
            "make_booking": {"error": "ILLEGAL_PHONE_NUMBER"},
            "caller_info": landline_caller,
            "invalid_phone_attempts": [
                {"phone_number": "abc123", "error": "ILLEGAL_PHONE_NUMBER"}
            ],
            "description": "Landline caller provides invalid number, must retry",
        },
        Scenario.MAKE_MASKED_PROVIDES_MOBILE: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-mask-mob",
                    "party_size": 2,
                    "phone_number": "07700900654",
                    "status": "confirmed",
                    "confirmation_number": 12505,
                }
            },
            "caller_info": withheld_caller,
            "provided_phone": {"phone_number": "07700900654", "country_code": 44},
            "description": "Withheld caller is asked for number, provides mobile, booking confirmed",
        },
        Scenario.MAKE_MASKED_PROVIDES_INVALID_GIVES_UP: {
            "availability": default_availability,
            "make_booking": {"error": "ILLEGAL_PHONE_NUMBER"},
            "caller_info": withheld_caller,
            "invalid_phone_attempts": [
                {"phone_number": "notaphone", "error": "ILLEGAL_PHONE_NUMBER"},
                {"phone_number": "stillwrong", "error": "ILLEGAL_PHONE_NUMBER"},
            ],
            "description": "Withheld caller provides invalid numbers repeatedly, gives up",
        },
        Scenario.MAKE_INTL_USE_CALLER_ID: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-intl-use",
                    "party_size": 2,
                    "phone_number": "2125551234",
                    "country_code": 1,
                    "status": "confirmed",
                    "confirmation_number": 12506,
                }
            },
            "caller_info": {
                "phone_number": "2125551234",
                "country_code": 1,
                "phone_type": "mobile",
            },
            "description": "International caller uses their caller ID number for booking",
        },
        Scenario.MAKE_INTL_PROVIDES_UK_MOBILE: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-intl-uk",
                    "party_size": 2,
                    "phone_number": "07700900987",
                    "status": "confirmed",
                    "confirmation_number": 12507,
                }
            },
            "caller_info": french_mobile_caller,
            "provided_phone": {"phone_number": "07700900987", "country_code": 44},
            "description": "International caller provides UK mobile number for booking instead",
        },
        # =====================================================================
        # MAKE BOOKING - ALTERNATIVES (1xx continued)
        # All include varied table types and multiple options
        # =====================================================================
        Scenario.MAKE_ALT_CLOSE_USER_ACCEPTS: {
            "availability": close_alternatives_availability
        },
        Scenario.MAKE_ALT_CLOSE_USER_ACCEPTS_EARLIER: {
            "availability": close_alternatives_availability
        },
        Scenario.MAKE_ALT_CLOSE_USER_ACCEPTS_LATER: {
            "availability": close_alternatives_availability
        },
        Scenario.MAKE_ALT_CLOSE_USER_DECLINES: {
            "availability": close_alternatives_availability
        },
        Scenario.MAKE_ALT_CLOSE_USER_TRIES_NEW_TIME: {
            "availability": close_alternatives_availability
        },
        Scenario.MAKE_ALT_CLOSE_USER_TRIES_NEW_DAY: {
            "availability": close_alternatives_availability
        },
        Scenario.MAKE_ALT_CLOSE_MANY_OPTIONS: {
            "availability": many_alternatives_availability
        },
        Scenario.MAKE_ALT_SAME_DAY_USER_ACCEPTS: {
            "availability": same_day_alternatives_availability
        },
        Scenario.MAKE_ALT_SAME_DAY_USER_DECLINES: {
            "availability": same_day_alternatives_availability
        },
        Scenario.MAKE_ALT_SAME_DAY_USER_TRIES_NEW_DAY: {
            "availability": same_day_alternatives_availability
        },
        Scenario.MAKE_ALT_SAME_DAY_EARLY_ONLY: {
            "availability": early_only_availability
        },
        Scenario.MAKE_ALT_SAME_DAY_LATE_ONLY: {"availability": late_only_availability},
        Scenario.MAKE_DAY_SCAN_SKIP_PAST_TIMES: {
            "availability": late_only_availability
        },
        Scenario.MAKE_ALT_DIFFERENT_TABLE_USER_ACCEPTS: {
            "availability": different_table_availability
        },
        Scenario.MAKE_ALT_DIFFERENT_TABLE_USER_DECLINES: {
            "availability": different_table_availability
        },
        Scenario.MAKE_ALT_DIFFERENT_AREA_USER_ACCEPTS: {
            "availability": {
                "exact_availability": None,
                "closest_availabilities": {
                    0: {
                        "type": "Standard",
                        "dining_areas": {"garden_terrace": {"default": {"outdoor"}}},
                    },
                },
                "other_availabilities": {
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            }
        },
        Scenario.MAKE_FULLY_BOOKED_USER_TRIES_NEW_DAY: {
            "availability_1": fully_booked_availability,  # First call: fully booked
            "availability_2": default_availability,  # Second call: availability found
        },
        Scenario.MAKE_FULLY_BOOKED_USER_GIVES_UP: {
            "availability": fully_booked_availability
        },
        Scenario.MAKE_FULLY_BOOKED_WEEK: {"availability": fully_booked_availability},
        Scenario.MAKE_FULLY_BOOKED_BUT_EXPERIENCE_AVAIL_ACCEPT: {
            "availability": fully_booked_but_experience,
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_FULLY_BOOKED_BUT_EXPERIENCE_AVAIL_DECLINE: {
            "availability": fully_booked_but_experience,
            "experiences": {"12345": standard_experiences["12345"]},
        },
        # =====================================================================
        # MAKE BOOKING - PAYMENT (1xx continued)
        # All include surrounding times where applicable
        # =====================================================================
        Scenario.MAKE_DEPOSIT_USER_ACCEPTS: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {
                            "type": "Deposit",
                            "id": "deposit-001",
                            "amount": 2500,
                            "denominator": 100,
                            "currency": "GBP",
                        }
                    },
                    "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Deposit", "id": "deposit-001"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Deposit", "id": "deposit-001"}
                        },
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                    60: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Deposit", "id": "deposit-001"}
                        },
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                },
            }
        },
        Scenario.MAKE_DEPOSIT_USER_DECLINES: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Deposit", "id": "deposit-001"}
                    },
                    "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Deposit", "id": "deposit-001"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            }
        },
        Scenario.MAKE_DEPOSIT_LARGE_PARTY: {
            "config_overrides": {
                "max_party_size": 20,  # Allow large party to proceed to deposit flow
            },
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {
                            "type": "Deposit",
                            "id": "deposit-large",
                            "amount": 5000,
                        }
                    },
                    "dining_areas": {"private_room": {"default": {"default"}}},
                },
                "closest_availabilities": {
                    60: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Deposit", "id": "deposit-large"}
                        },
                        "dining_areas": {"private_room": {"default": {"default"}}},
                    },
                },
            },
        },
        Scenario.MAKE_DEPOSIT_WEEKEND: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Deposit", "id": "deposit-weekend"}
                    },
                    "dining_areas": {
                        "main": {"default": {"default", "outdoor", "bar"}}
                    },
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Deposit", "id": "deposit-weekend"}
                        },
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Deposit", "id": "deposit-weekend"}
                        },
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                },
            }
        },
        Scenario.MAKE_CARD_HOLD_USER_ACCEPTS: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Hold", "id": "hold-001"}
                    },
                    "dining_areas": {"main": {"default": {"default", "highTop"}}},
                },
                "closest_availabilities": {
                    -15: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Hold", "id": "hold-001"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Hold", "id": "hold-001"}
                        },
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                },
            }
        },
        Scenario.MAKE_CARD_HOLD_USER_DECLINES: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Hold", "id": "hold-001"}
                    },
                    "dining_areas": {"main": {"default": {"default"}}},
                },
            }
        },
        Scenario.MAKE_CARD_HOLD_NO_SHOW_POLICY: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {
                            "type": "Hold",
                            "id": "noshow-001",
                            "amount": 2500,
                            "denominator": 100,
                            "currency": "GBP",
                        }
                    },
                    "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                },
                "closest_availabilities": {
                    15: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Hold", "id": "noshow-001"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            }
        },
        Scenario.MAKE_PREPAY_USER_ACCEPTS: {
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {
                        "12347": {"type": "Prepayment", "id": "prepay-001"}
                    },
                    "dining_areas": {"main": {"12347": {"default"}}},
                    "experience_ids": {12347},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                },
            },
            "experiences": {"12347": standard_experiences["12347"]},
        },
        Scenario.MAKE_PREPAY_USER_DECLINES: {
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {
                        "12347": {"type": "Prepayment", "id": "prepay-001"}
                    },
                    "dining_areas": {"main": {"12347": {"default"}}},
                    "experience_ids": {12347},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            },
            "experiences": {"12347": standard_experiences["12347"]},
        },
        Scenario.MAKE_PREPAY_EXPENSIVE: {
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {
                        "12349": {"type": "Prepayment", "id": "prepay-vip"}
                    },
                    "dining_areas": {"private": {"12349": {"default"}}},
                    "experience_ids": {12349},
                },
            },
            "experiences": {
                "12349": {
                    "experience_id": 12349,
                    "name": "VIP Chef's Table",
                    "description": "8-course menu at the chef's table",
                    "bookable": True,
                    "version": 1,
                    "price_info": {
                        "currency_code": "GBP",
                        "multiplier": 100,
                        "price_type": "per_person",
                        "prepayment_required": True,
                        "prices": [
                            {
                                "price_id": "vip",
                                "min_unit_amount": 15000,
                                "price_title": "VIP Experience",
                            }
                        ],
                    },
                }
            },
        },
        Scenario.MAKE_MIXED_SOME_SLOTS_FREE: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Deposit", "id": "deposit-001"}
                    },
                    "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""}
                        },
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                    60: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""}
                        },
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                },
            }
        },
        # =====================================================================
        # MAKE BOOKING - EXPERIENCES (2xx)
        # All include standard booking and nearby times
        # =====================================================================
        Scenario.MAKE_EXP_SINGLE_USER_ACCEPTS: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12345": {"type": "None", "id": ""},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor", "bar"},
                            "12345": {"default"},
                        },
                        "private": {"12345": {"default"}},
                    },
                    "experience_ids": {12345},
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""},
                            "12345": {"type": "None", "id": ""},
                        },
                        "dining_areas": {
                            "main": {"default": {"default"}, "12345": {"default"}}
                        },
                        "experience_ids": {12345},
                    },
                    60: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_SINGLE_USER_DECLINES: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12345": {"type": "None", "id": ""},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor"},
                            "12345": {"default"},
                        }
                    },
                    "experience_ids": {12345},
                },
                "closest_availabilities": {
                    -15: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "highTop"}}},
                    },
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_MULTIPLE_USER_SELECTS: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12345": {"type": "None", "id": ""},
                        "12346": {"type": "None", "id": ""},
                        "12348": {"type": "None", "id": ""},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor"},
                            "12345": {"default"},
                            "12346": {"default"},
                            "12348": {"default"},
                        }
                    },
                    "experience_ids": {12345, 12346, 12348},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            },
            "experiences": {
                "12345": standard_experiences["12345"],
                "12346": standard_experiences["12346"],
                "12348": standard_experiences["12348"],
            },
        },
        Scenario.MAKE_EXP_MULTIPLE_USER_DECLINES_ALL: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12345": {"type": "None", "id": ""},
                        "12346": {"type": "None", "id": ""},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor", "bar"},
                            "12345": {"default"},
                            "12346": {"default"},
                        }
                    },
                    "experience_ids": {12345, 12346},
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "highTop"}}},
                    },
                },
            },
            "experiences": {
                "12345": standard_experiences["12345"],
                "12346": standard_experiences["12346"],
            },
        },
        Scenario.MAKE_EXP_MANY_OPTIONS: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12345": {"type": "None", "id": ""},
                        "12346": {"type": "None", "id": ""},
                        "12347": {"type": "Prepayment", "id": "prepay-001"},
                        "12348": {"type": "None", "id": ""},
                        "12350": {"type": "None", "id": ""},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor"},
                            "12345": {"default"},
                            "12346": {"default"},
                            "12347": {"default"},
                            "12348": {"default"},
                            "12350": {"default"},
                        }
                    },
                    "experience_ids": {12345, 12346, 12347, 12348, 12350},
                },
            },
            "experiences": many_experiences,
        },
        Scenario.MAKE_EXP_PRICES_USER_SELECTS: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12347": {"type": "Prepayment", "id": "prepay-002"},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor"},
                            "12347": {"default"},
                        }
                    },
                    "experience_ids": {12347},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            },
            "experiences": {
                "12347": {
                    "experience_id": 12347,
                    "name": "Theatre Menu",
                    "description": "Pre-theatre 3-course dinner",
                    "bookable": True,
                    "version": 2,
                    "price_info": {
                        "currency_code": "GBP",
                        "multiplier": 100,
                        "price_type": "per_person",
                        "prepayment_required": True,
                        "prices": [
                            {
                                "price_id": "food",
                                "min_unit_amount": 4500,
                                "price_title": "Food only",
                            },
                            {
                                "price_id": "wine",
                                "min_unit_amount": 6500,
                                "price_title": "With wine pairing",
                            },
                        ],
                    },
                }
            },
        },
        Scenario.MAKE_EXP_PRICES_MULTIPLE_TIERS: {
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {
                        "12349": {"type": "Prepayment", "id": "prepay-tiers"}
                    },
                    "dining_areas": {"private": {"12349": {"default"}}},
                    "experience_ids": {12349},
                },
            },
            "experiences": {
                "12349": {
                    "experience_id": 12349,
                    "name": "Tasting Experience",
                    "description": "Multi-course tasting menu",
                    "bookable": True,
                    "version": 1,
                    "price_info": {
                        "currency_code": "GBP",
                        "multiplier": 100,
                        "price_type": "per_person",
                        "prepayment_required": True,
                        "prices": [
                            {
                                "price_id": "standard",
                                "min_unit_amount": 5500,
                                "price_title": "Standard (5 courses)",
                            },
                            {
                                "price_id": "premium",
                                "min_unit_amount": 8500,
                                "price_title": "Premium (7 courses)",
                            },
                            {
                                "price_id": "vip",
                                "min_unit_amount": 12500,
                                "price_title": "VIP (10 courses)",
                            },
                        ],
                    },
                }
            },
        },
        Scenario.MAKE_EXP_WITH_DEPOSIT_ACCEPTED: {
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {
                        "12349": {"type": "Deposit", "id": "dep-private"}
                    },
                    "dining_areas": {"private": {"12349": {"default"}}},
                    "experience_ids": {12349},
                },
                "closest_availabilities": {
                    60: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                },
            },
            "experiences": {"12349": standard_experiences["12349"]},
        },
        Scenario.MAKE_EXP_WITH_PREPAY_ACCEPTED: {
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {
                        "12347": {"type": "Prepayment", "id": "prepay-003"}
                    },
                    "dining_areas": {"main": {"12347": {"default"}}},
                    "experience_ids": {12347},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            },
            "experiences": {"12347": standard_experiences["12347"]},
        },
        Scenario.MAKE_EXP_SEASONAL_MENU: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12352": {"type": "Prepayment", "id": "prepay-xmas"},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor"},
                            "12352": {"default"},
                        }
                    },
                    "experience_ids": {12352},
                },
            },
            "experiences": {
                "12352": {
                    "experience_id": 12352,
                    "name": "Festive Menu",
                    "description": "Special seasonal 5-course menu",
                    "bookable": True,
                    "version": 1,
                    "price_info": {
                        "currency_code": "GBP",
                        "multiplier": 100,
                        "price_type": "per_person",
                        "prepayment_required": True,
                        "prices": [
                            {
                                "price_id": "festive",
                                "min_unit_amount": 8900,
                                "price_title": "Festive Menu",
                            }
                        ],
                    },
                }
            },
        },
        Scenario.MAKE_EXP_WINE_PAIRING: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12348": {"type": "None", "id": ""},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor"},
                            "12348": {"default"},
                        }
                    },
                    "experience_ids": {12348},
                },
            },
            "experiences": {"12348": standard_experiences["12348"]},
        },
        Scenario.MAKE_EXP_AND_STANDARD_BOTH_AVAIL: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "None", "id": ""},
                        "12345": {"type": "None", "id": ""},
                    },
                    "dining_areas": {
                        "main": {
                            "default": {"default", "outdoor", "bar", "highTop"},
                            "12345": {"default"},
                        }
                    },
                    "experience_ids": {12345},
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""},
                            "12345": {"type": "None", "id": ""},
                        },
                        "dining_areas": {
                            "main": {"default": {"default"}, "12345": {"default"}}
                        },
                        "experience_ids": {12345},
                    },
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_STANDARD_AT_EXACT_EXP_AT_ALTS_CHOOSE_STANDARD: {
            # Scenario 2: Standard at exact time, experiences at alternatives only - user chooses standard
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "main": {"default": {"default", "outdoor", "bar"}}
                    },
                },  # No experience at exact
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""},
                            "12345": {"type": "None", "id": ""},
                        },
                        "dining_areas": {
                            "main": {"default": {"default"}, "12345": {"default"}}
                        },
                        "experience_ids": {12345},
                    },  # Experience at 30min later
                    60: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_STANDARD_AT_EXACT_EXP_AT_ALTS_CHOOSE_EXP: {
            # Scenario 2: Standard at exact time, experiences at alternatives only - user chooses experience at alt time
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "main": {"default": {"default", "outdoor", "bar"}}
                    },
                },  # No experience at exact
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""},
                            "12345": {"type": "None", "id": ""},
                        },
                        "dining_areas": {
                            "main": {"default": {"default"}, "12345": {"default"}}
                        },
                        "experience_ids": {12345},
                    },  # Experience at 30min later
                    60: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_ONLY_EXP_AT_EXACT_STANDARD_AT_ALTS_CHOOSE_EXP: {
            # Scenario 3: Only experiences at exact time, standard at alternatives - user chooses experience
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {"12345": {"type": "None", "id": ""}},
                    "dining_areas": {"private": {"12345": {"default"}}},
                    "experience_ids": {12345},
                },  # Only experience at exact
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },  # Standard at 30min earlier
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },  # Standard at 30min later
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_ONLY_EXP_AT_EXACT_STANDARD_AT_ALTS_CHOOSE_STANDARD: {
            # Scenario 3: Only experiences at exact time, standard at alternatives - user chooses standard at alt time
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {"12345": {"type": "None", "id": ""}},
                    "dining_areas": {"private": {"12345": {"default"}}},
                    "experience_ids": {12345},
                },  # Only experience at exact
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },  # Standard at 30min earlier
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },  # Standard at 30min later
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_NO_EXACT_EXP_AT_ALTS_CHOOSE_EXP: {
            # No exact availability, experiences at alternatives - user chooses experience
            "availability": {
                "exact_availability": None,  # No exact match
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""},
                            "12345": {"type": "None", "id": ""},
                        },
                        "dining_areas": {
                            "main": {"default": {"default"}, "12345": {"default"}}
                        },
                        "experience_ids": {12345},
                    },  # Experience at 30min later
                    60: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        Scenario.MAKE_EXP_NO_EXACT_EXP_AT_ALTS_CHOOSE_STANDARD: {
            # No exact availability, experiences at alternatives - user chooses standard alternative
            "availability": {
                "exact_availability": None,  # No exact match
                "closest_availabilities": {
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""},
                            "12345": {"type": "None", "id": ""},
                        },
                        "dining_areas": {
                            "main": {"default": {"default"}, "12345": {"default"}}
                        },
                        "experience_ids": {12345},
                    },  # Experience at 30min later
                    60: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "bar"}}},
                    },  # Standard only at 60min later
                },
            },
            "experiences": {"12345": standard_experiences["12345"]},
        },
        # =====================================================================
        # MAKE BOOKING - TABLE TYPES & CONSTRAINTS (2xx continued)
        # =====================================================================
        Scenario.MAKE_TABLE_TYPE_BAR: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "main": {"default": {"default", "outdoor", "highTop", "bar"}}
                    },
                }
            }
        },
        Scenario.MAKE_TABLE_TYPE_DEFAULT: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {
                        "main": {"default": {"default", "outdoor", "highTop", "bar"}}
                    },
                }
            }
        },
        Scenario.MAKE_TABLE_TYPE_UNAVAILABLE: {
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {"default": {"type": "None", "id": ""}},
                    "dining_areas": {"main": {"default": {"default"}}},
                },
                "closest_availabilities": {
                    60: {
                        "type": "Standard",
                        "dining_areas": {"patio": {"default": {"outdoor"}}},
                    }
                },
            }
        },
        Scenario.MAKE_RESTAURANT_CLOSED: {
            "availability": {"error": "RESTAURANT_CLOSED"},
            "description": "Restaurant closed today - should be detected by handle_restaurant_closed before availability check",
        },
        Scenario.MAKE_RESTAURANT_CLOSED_HOLIDAY: {
            "availability": {"error": "RESTAURANT_CLOSED"}
        },
        Scenario.MAKE_OUTSIDE_HOURS: {"availability": {"error": "RESTAURANT_CLOSED"}},
        Scenario.NAMED_DAYS_CHRONOLOGICAL: {
            "availability": default_availability,
        },
        Scenario.MAKE_PARTY_TOO_LARGE_TRANSFER: {
            "availability": {"error": "OVER_MAX_GROUP_SIZE"}
        },
        Scenario.MAKE_PARTY_LARGE_DEPOSIT_ACCEPTED: {
            "config_overrides": {
                "max_party_size": 20,  # Allow large party to proceed to deposit flow
            },
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Deposit", "id": "large-party"}
                    },
                    "dining_areas": {"private": {"default": {"default"}}},
                }
            },
        },
        Scenario.MAKE_PARTY_LARGE_DEPOSIT_DECLINED: {
            "config_overrides": {
                "max_party_size": 20,  # Allow large party to proceed to deposit flow
            },
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Deposit", "id": "large-party"}
                    },
                    "dining_areas": {"private": {"default": {"default"}}},
                }
            },
        },
        Scenario.MAKE_DATETIME_IN_PAST: {
            "availability": {"error": "DATE_TIME_IN_PAST"}
        },
        # Only the first check is too soon; the earliest time offered after it is bookable.
        Scenario.MAKE_DATETIME_TOO_SOON: {
            "availability_1": {"error": "INVALID_START_DATE_TIME"},
            "availability": default_availability,
        },
        Scenario.MAKE_DATETIME_MIDNIGHT: {"availability": default_availability},
        # =====================================================================
        # LOOKUP BOOKING (3xx)
        # All include full booking details
        # =====================================================================
        Scenario.LOOKUP_NONE_USER_TRIES_ALT_NUMBER: {
            "bookings_1": [],  # First lookup: no booking
            "bookings_2": single_booking,  # Second lookup: booking found
        },
        Scenario.LOOKUP_NONE_USER_GIVES_UP: {"bookings": []},
        Scenario.LOOKUP_NONE_WRONG_RESTAURANT: {"bookings": []},
        Scenario.LOOKUP_SINGLE_USER_CONFIRMS: {"bookings": single_booking},
        Scenario.LOOKUP_SINGLE_USER_CANCELS: {
            "bookings": single_booking,
        },
        Scenario.LOOKUP_SINGLE_USER_KEEPS: {"bookings": single_booking},
        Scenario.LOOKUP_SINGLE_USER_MODIFIES: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.LOOKUP_SINGLE_WITH_NOTES: {"bookings": single_booking_with_notes},
        Scenario.LOOKUP_SINGLE_LARGE_PARTY: {"bookings": large_party_booking},
        Scenario.LOOKUP_SINGLE_TONIGHT: {"bookings": tonight_booking},
        Scenario.LOOKUP_SINGLE_TOMORROW: {"bookings": tomorrow_booking},
        Scenario.LOOKUP_SINGLE_NOT_MODIFIABLE: {
            "bookings": not_modifiable_booking,
            "availability": default_availability,
            "modify_booking": {"error": "REDIRECT_TO_HOST"},
        },
        Scenario.LOOKUP_SINGLE_NOT_CANCELLABLE: {
            "bookings": not_cancellable_booking,
            "cancel_booking": {"error": "REDIRECT_TO_HOST"},
        },
        Scenario.LOOKUP_TWO_USER_SELECTS_FIRST: {"bookings": two_bookings},
        Scenario.LOOKUP_TWO_USER_SELECTS_SECOND: {"bookings": two_bookings},
        Scenario.LOOKUP_TWO_SAME_DAY_DIFFERENT_TIMES: {
            "bookings": two_bookings_same_day,
            "caller_info": {
                "phone_number": "7455701126",
                "country_code": 44,
                "phone_type": "mobile",
            },
        },
        Scenario.LOOKUP_TWO_CONSECUTIVE_DAYS: {
            "bookings": [
                {
                    "reservation_id": "res-consec-a",
                    "party_size": 2,
                    "first_name": "Tom",
                    "last_name": "Baker",
                    "days_ahead": 1,
                    "hour": 19,
                    "confirmation_number": 12380,
                },
                {
                    "reservation_id": "res-consec-b",
                    "party_size": 2,
                    "first_name": "Tom",
                    "last_name": "Baker",
                    "days_ahead": 2,
                    "hour": 19,
                    "confirmation_number": 12381,
                },
            ]
        },
        Scenario.LOOKUP_MULTI_USER_SELECTS_BY_DATE: {"bookings": multiple_bookings},
        Scenario.LOOKUP_MULTI_USER_SELECTS_BY_TIME: {"bookings": multiple_bookings},
        Scenario.LOOKUP_MULTI_MANY_BOOKINGS: {"bookings": many_bookings},
        Scenario.LOOKUP_EXP_USER_CONFIRMS: {"bookings": experience_booking},
        Scenario.LOOKUP_EXP_USER_CANCELS: {
            "bookings": experience_booking,
        },
        Scenario.LOOKUP_EXP_WITH_PREPAYMENT: {"bookings": prepaid_experience_booking},
        Scenario.LOOKUP_BOOKING_IN_PAST: {
            "bookings": [
                {
                    "reservation_id": "res-past",
                    "party_size": 2,
                    "first_name": "Old",
                    "last_name": "Booking",
                    "date_time": "2024-01-15T19:00",
                    "status": "completed",
                    "confirmation_number": 12385,
                }
            ]
        },
        Scenario.LOOKUP_INVALID_PHONE: {"bookings": {"error": "ILLEGAL_PHONE_NUMBER"}},
        Scenario.LOOKUP_BOOKING_SAME_NAME_DIFFERENT_SIZES: {
            "bookings": [
                {
                    "reservation_id": "res-size-a",
                    "party_size": 2,
                    "first_name": "Alex",
                    "last_name": "Morgan",
                    "days_ahead": 2,
                    "hour": 19,
                    "confirmation_number": 12386,
                },
                {
                    "reservation_id": "res-size-b",
                    "party_size": 6,
                    "first_name": "Alex",
                    "last_name": "Morgan",
                    "days_ahead": 2,
                    "hour": 20,
                    "confirmation_number": 12387,
                },
            ]
        },
        # Phone number flow scenarios - CCA lookup
        Scenario.LOOKUP_MOBILE_FOUND: {
            "bookings": single_booking,
            "caller_info": second_mobile_caller,
            "description": "Mobile caller, booking found immediately via caller ID",
        },
        Scenario.LOOKUP_MOBILE_NOT_FOUND_PROVIDES_ALT: {
            "bookings_1": [],  # First lookup (caller ID) returns empty
            "bookings_2": single_booking,  # Second lookup (alt number) finds booking
            "caller_info": second_mobile_caller,
            "provided_phone": {"phone_number": "07700900789", "country_code": 44},
            "description": "Mobile caller no booking found, provides alternative number, booking found",
        },
        Scenario.LOOKUP_MOBILE_NOT_FOUND_NO_ALT: {
            "bookings": [],
            "caller_info": second_mobile_caller,
            "description": "Mobile caller no booking found, has no other number to try",
        },
        Scenario.LOOKUP_NUMBER_UNKNOWN: {
            "bookings": [],
            "description": "User says they don't know the phone number → number_unknown → optionally request transfer",
        },
        Scenario.LOOKUP_LANDLINE_FOUND: {
            "bookings": [
                {
                    "reservation_id": "res-landline",
                    "party_size": 2,
                    "first_name": "John",
                    "last_name": "Smith",
                    "days_ahead": 1,
                    "hour": 19,
                    "phone_number": "2079460123",
                    "country_code": 44,
                    "confirmation_number": 12345,
                    "status": "Modifiable",
                }
            ],
            "caller_info": landline_caller,
            "description": "Landline caller, booking found via caller ID",
        },
        Scenario.LOOKUP_LANDLINE_NOT_FOUND: {
            "bookings": [],
            "caller_info": landline_caller,
            "description": "Landline caller, no booking found, offers to transfer to restaurant",
        },
        Scenario.LOOKUP_MASKED_PROVIDES_MOBILE_FOUND: {
            "bookings": single_booking,  # Found after user provides number
            "caller_info": withheld_caller,
            "provided_phone": {"phone_number": "07700900654", "country_code": 44},
            "description": "Withheld caller provides mobile number, booking found",
        },
        Scenario.LOOKUP_MASKED_PROVIDES_MOBILE_NOT_FOUND: {
            "bookings": [],
            "caller_info": withheld_caller,
            "provided_phone": {"phone_number": "07700900000", "country_code": 44},
            "description": "Withheld caller provides mobile number, no booking found",
        },
        Scenario.LOOKUP_MASKED_PROVIDES_INVALID: {
            "bookings": [],
            "caller_info": withheld_caller,
            "invalid_phone_attempts": [
                {"phone_number": "badnumber", "error": "ILLEGAL_PHONE_NUMBER"}
            ],
            "description": "Withheld caller provides invalid number, must retry",
        },
        Scenario.LOOKUP_INTL_FOUND: {
            "bookings_1": [],  # First lookup (caller ID) returns empty
            "bookings_2": [
                {
                    "reservation_id": "res-intl-lookup",
                    "party_size": 4,
                    "first_name": "Mike",
                    "last_name": "Johnson",
                    "days_ahead": 2,
                    "hour": 19,
                    "phone_number": "2125559876",
                    "country_code": 1,
                    "confirmation_number": 12510,
                }
            ],  # Second lookup (provided number) finds booking
            "caller_info": {
                "phone_number": "2125559876",
                "country_code": 1,
                "phone_type": "mobile",
            },
            "description": "International caller, booking found via provided phone number",
        },
        Scenario.LOOKUP_INTL_NOT_FOUND_PROVIDES_UK: {
            "bookings_1": [],  # First lookup: no booking found on intl number
            "bookings_2": [
                {
                    "reservation_id": "res-uk-found",
                    "party_size": 2,
                    "first_name": "John",
                    "last_name": "Smith",
                    "days_ahead": 1,
                    "hour": 19,
                    "phone_number": "7700900321",
                    "country_code": 44,
                    "confirmation_number": 12345,
                    "status": "Modifiable",
                }
            ],  # Second lookup: booking found on UK number
            "caller_info": french_mobile_caller,
            "description": "International caller no booking, provides UK number, booking found",
        },
        # =====================================================================
        # CANCEL BOOKING (4xx)
        # =====================================================================
        Scenario.CANCEL_SUCCESS: {"bookings": single_booking},
        Scenario.CANCEL_USER_CHANGES_MIND: {"bookings": single_booking},
        Scenario.CANCEL_REQUIRES_HOST: {
            "bookings": [
                {"reservation_id": "res-host", "party_size": 8, "days_ahead": 1}
            ],
            "cancel_booking": {"error": "REDIRECT_TO_HOST"},
        },
        Scenario.CANCEL_EXPERIENCE: {
            "bookings": experience_booking,
        },
        Scenario.CANCEL_NOT_FOUND: {
            "bookings": [],
            "cancel_booking": {"error": "INVALID_RID_OR_RES_ID"},
        },
        # =====================================================================
        # MODIFY BOOKING (5xx)
        # All include realistic availability responses
        # =====================================================================
        Scenario.MODIFY_TIME_SUCCESS: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_TIME_EARLIER: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_TIME_LATER: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_DATE_SUCCESS: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_DATE_SAME_WEEK: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_DATE_NEXT_WEEK: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_PARTY_SIZE_SUCCESS: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_PARTY_SIZE_INCREASE: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_PARTY_SIZE_DECREASE: {
            "bookings": [
                {
                    "reservation_id": "res-006",
                    "party_size": 6,
                    "first_name": "Kate",
                    "last_name": "Wilson",
                    "days_ahead": 2,
                    "hour": 19,
                    "confirmation_number": 12390,
                }
            ],
            "availability": default_availability,
        },
        Scenario.MODIFY_ALL_DETAILS_SUCCESS: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_ADD_NOTES: {
            "bookings": single_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_ADD_NOTES_ONLY: {
            "bookings": modify_notes_only_booking,
        },
        Scenario.MODIFY_CHANGE_TABLE_TYPE: {
            "bookings": single_booking,
            "availability": multi_area_availability,
        },
        Scenario.MODIFY_UNAVAIL_USER_ACCEPTS_ALT: {
            "bookings": single_booking,
            "availability": close_alternatives_availability,
        },
        Scenario.MODIFY_UNAVAIL_USER_KEEPS_ORIGINAL: {
            "bookings": single_booking,
            "availability": close_alternatives_availability,
        },
        Scenario.MODIFY_UNAVAIL_MANY_ALTERNATIVES: {
            "bookings": single_booking,
            "availability": many_alternatives_availability,
        },
        Scenario.MODIFY_DATE_UNAVAILABLE: {
            "bookings": single_booking,
            "availability_1": fully_booked_availability,  # First check (new date): fully booked
            "availability_2": default_availability,  # Second check (different date): available
        },
        Scenario.MODIFY_NEW_DATE_FULLY_BOOKED: {
            "bookings": single_booking,
            "availability": fully_booked_availability,
        },
        Scenario.MODIFY_REQUIRES_HOST: {
            "bookings": large_party_booking,
            "modify_booking": {"error": "REDIRECT_TO_HOST"},
        },
        Scenario.MODIFY_EXPERIENCE: {
            "bookings": experience_booking,
            # The booking's own experience runs at the time asked for and around it.
            "availability": {
                "exact_availability": {
                    "type": "Experience",
                    "cancellation_policies": {"12345": {"type": "None", "id": ""}},
                    "dining_areas": {"main": {"12345": {"default"}}},
                    "experience_ids": {12345},
                },
                "closest_availabilities": {
                    30: {
                        "type": "Experience",
                        "cancellation_policies": {"12345": {"type": "None", "id": ""}},
                        "dining_areas": {"main": {"12345": {"default"}}},
                        "experience_ids": {12345},
                    },
                },
            },
        },
        Scenario.MODIFY_EXPERIENCE_PREPAID: {
            "bookings": prepaid_experience_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_EXPERIENCE_MULTI_PRICE: {
            "bookings": [
                {
                    "reservation_id": "res-exp-003",
                    "party_size": 4,
                    "first_name": "Jane",
                    "last_name": "Doe",
                    "experience_id": 12350,
                    "days_ahead": 3,
                    "hour": 12,
                    "special_request": None,
                    "confirmation_number": 12366,
                    "status": "Modifiable",
                },
            ],
            "experiences": {
                "12350": {
                    "experience_id": 12350,
                    "name": "Set Lunch",
                    "description": "Two or three courses",
                    "bookable": True,
                    "version": 3,
                    "price_info": {
                        "currency_code": "GBP",
                        "multiplier": 100,
                        "price_type": "per_person",
                        "prepayment_required": False,
                        "prices": [
                            {
                                "price_id": 9101,
                                "min_unit_amount": 4500,
                                "price_title": "2 courses",
                            },
                            {
                                "price_id": 9102,
                                "min_unit_amount": 5500,
                                "price_title": "3 courses",
                            },
                        ],
                    },
                },
            },
        },
        Scenario.MODIFY_PAST_BOOKING: {
            "bookings": [
                {
                    "reservation_id": "res-past",
                    "party_size": 2,
                    "first_name": "Past",
                    "last_name": "Booking",
                    "date_time": "2024-01-15T19:00",
                    "status": "completed",
                    "confirmation_number": 12391,
                }
            ],
            "modify_booking": {"error": "CANNOT_MODIFY_RESERVATION_IN_PAST"},
        },
        Scenario.MODIFY_SAME_DAY_BOOKING: {
            "bookings": tonight_booking,
            "availability": default_availability,
        },
        Scenario.MODIFY_DEPOSIT_BOOKING: {
            "bookings": [
                {
                    "reservation_id": "res-dep",
                    "party_size": 4,
                    "first_name": "Deposit",
                    "last_name": "Customer",
                    "days_ahead": 3,
                    "hour": 19,
                    "confirmation_number": 12392,
                    "cancellation_type": "Deposit",
                }
            ],
            "availability": default_availability,
        },
        Scenario.MODIFY_CARD_HOLD_SAME: {
            "bookings": [
                {
                    "reservation_id": "res-12394",
                    "party_size": 2,
                    "first_name": "Emma",
                    "last_name": "Clarke",
                    "days_ahead": 3,
                    "hour": 19,
                    "confirmation_number": 12394,
                }
            ],
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Hold", "id": "hold-001"}
                    },
                    "dining_areas": {"main": {"default": {"default"}}},
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Hold", "id": "hold-001"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Hold", "id": "hold-001"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            },
        },
        Scenario.MODIFY_CARD_HOLD_NEW: {
            "bookings": [
                {
                    "reservation_id": "res-12395",
                    "party_size": 2,
                    "first_name": "Oliver",
                    "last_name": "Hughes",
                    "days_ahead": 3,
                    "hour": 19,
                    "confirmation_number": 12395,
                }
            ],
            "availability": {
                "exact_availability": {
                    "type": "Standard",
                    "cancellation_policies": {
                        "default": {"type": "Hold", "id": "hold-001"}
                    },
                    "dining_areas": {"main": {"default": {"default"}}},
                },
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": "no-card"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                    30: {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "Hold", "id": "hold-001"}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            },
        },
        Scenario.MODIFY_PARTY_SIZE_DECREASE_FULLY_BOOKED: {
            "bookings": [
                {
                    "reservation_id": "res-007",
                    "party_size": 4,
                    "first_name": "Jordan",
                    "last_name": "Lee",
                    "days_ahead": 2,
                    "hour": 19,
                    "confirmation_number": 12393,
                }
            ],
            "availability": fully_booked_availability,
        },
        Scenario.MODIFY_MULTI_USER_SWITCHES_BOOKING: {
            "bookings": two_bookings,
            "availability": default_availability,
        },
        # =====================================================================
        # API ERRORS & EDGE CASES (900s)
        # =====================================================================
        Scenario.API_TIMEOUT: {
            "availability": {"error": "API_EXCEPTION"},
            "bookings": {"error": "API_EXCEPTION"},
        },
        Scenario.API_SERVER_ERROR: {
            "availability": {"error": "API_EXCEPTION"},
            "bookings": {"error": "API_EXCEPTION"},
        },
        Scenario.API_INVALID_TOKEN: {
            "availability": {"error": "INVALID_TOKEN"},
            "bookings": {"error": "INVALID_TOKEN"},
        },
        Scenario.API_RATE_LIMITED: {"availability": {"error": "API_EXCEPTION"}},
        Scenario.EDGE_UNICODE_NAME: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-unicode",
                    "first_name": "José",
                    "last_name": "García-Müller",
                    "party_size": 2,
                }
            },
        },
        Scenario.EDGE_LONG_NOTES: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-notes",
                    "party_size": 6,
                    "special_request": "Guest 1: Vegetarian. Guest 2: Gluten-free. Guest 3: Nut allergy. Window seat.",
                }
            },
        },
        Scenario.EDGE_SPECIAL_CHARS: {
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-chars",
                    "special_request": "Allergy to 'tree nuts' & shellfish",
                }
            },
        },
        Scenario.EDGE_INTL_PHONE: {
            "bookings": [
                {
                    "reservation_id": "res-intl",
                    "party_size": 2,
                    "phone_number": "2125551234",
                    "country_code": 1,
                    "days_ahead": 1,
                }
            ]
        },
        Scenario.EDGE_CONCURRENT_BOOKING: {
            "availability": default_availability,
            "lock_slot": {"error": "NO_AVAILABILITY"},
        },
        Scenario.EDGE_TIMEZONE: {"availability": default_availability},
        # =====================================================================
        # CONFIG FLAG SCENARIOS
        # These scenarios set config_overrides that are applied to conv.state
        # to test behavior when configuration flags are enabled/disabled.
        # =====================================================================
        # Make booking constraints - config flags
        Scenario.CONFIG_BOOKING_DISABLED: {
            # Test flow-specific flag: make_booking_enabled=False
            "config_overrides": {
                "make_booking_enabled": False,
            },
            "availability": default_availability,
            "description": "Make booking disabled - agent should transfer when make_booking flow is triggered",
        },
        Scenario.CONFIG_MAX_PARTY_6: {
            "config_overrides": {
                "max_party_size": 6,
            },
            "availability": default_availability,
            "description": "Max party size is 6 - party of 7+ triggers large party transfer flow",
        },
        Scenario.CONFIG_MAX_PARTY_20: {
            "config_overrides": {
                "max_party_size": 20,
            },
            "availability": default_availability,
            "description": "Max party size is 20 - larger parties can book normally",
        },
        Scenario.CONFIG_WALK_IN_ONLY: {
            # Simulates restaurant with no RID - all booking flows disabled
            "config_overrides": {
                "make_booking_enabled": False,
                "amend_booking_enabled": False,
                "cancel_booking_enabled": False,
            },
            "description": "Walk-in only restaurant (no RID) - should transfer when any booking flow is triggered",
        },
        # Experiences config
        Scenario.CONFIG_EXPERIENCES_DISABLED: {
            "config_overrides": {
                "experiences_enabled": False,
            },
            "availability": default_availability,  # Regular availability (no experiences)
            "experiences": {},  # No active experiences
            "description": "Experiences disabled - if user asks about special menus/experiences, explain they're not available",
        },
        Scenario.CONFIG_V2_AVAILABILITY_ENABLED: {
            "config_overrides": {
                "v2_availability_enabled": True,
            },
            "availability": default_availability,
            "description": "V2 availability enabled - availability results are cross-checked against the consumer-facing API",
        },
        # Cancel config
        Scenario.CONFIG_CANCEL_DISABLED: {
            "config_overrides": {
                "cancel_booking_enabled": False,
            },
            "bookings": single_booking,
            "description": "Cancel disabled - user wants to cancel but should be transferred to host",
        },
        # Amend/Modify config
        Scenario.CONFIG_AMEND_DISABLED: {
            "config_overrides": {
                "amend_booking_enabled": False,
            },
            "bookings": single_booking,
            "availability": default_availability,
            "description": "Amend disabled - user wants to modify but should be transferred to host",
        },
        # CSAT config
        Scenario.CONFIG_CSAT_ENABLED: {
            "config_overrides": {
                "csat_enabled": True,
            },
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-csat-on",
                    "party_size": 2,
                    "status": "confirmed",
                    "confirmation_number": 12399,
                }
            },
            "description": "CSAT enabled - after successful booking, agent should offer CSAT survey",
        },
        Scenario.CONFIG_CSAT_DISABLED: {
            "config_overrides": {
                "csat_enabled": False,
            },
            "availability": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-csat-off",
                    "party_size": 2,
                    "status": "confirmed",
                    "confirmation_number": 12398,
                }
            },
            "description": "CSAT disabled - after successful booking, call ends without survey",
        },
        # OOH (Outside Office Hours) test - skip the default OOH bypass
        Scenario.CONFIG_OOH_ENABLED: {
            # Test mode reads out-of-hours from this override, not from the clock
            "config_overrides": {"is_ooh": True},
            "skip_ooh_bypass": True,
            "availability": default_availability,
            "description": "OOH enabled - tests that transfers go to voicemail when restaurant is closed",
        },
        Scenario.CONFIG_SMS_DISABLED: {
            "config_overrides": {
                "sms_enabled": False,  # SMS disabled by default - test default behavior
            },
            "description": "SMS disabled - agent does not offer SMS for FAQ topics (menu/address/email)",
        },
        # =====================================================================
        # SMS FLOW (670-684)
        # =====================================================================
        # Standalone SMS scenarios (triggered from topics)
        Scenario.SMS_CALLER_ACCEPTS: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": mobile_caller,
            "description": "Valid caller number, user accepts permission to send SMS",
        },
        Scenario.SMS_CALLER_REJECTS: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": mobile_caller,
            "provided_phone": {"phone_number": "07455701126", "country_code": 44},
            "description": "Valid caller number, user rejects and provides alternative number",
        },
        Scenario.SMS_COLLECT_NUMBER: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": withheld_caller,
            "provided_phone": {"phone_number": "07455701126", "country_code": 44},
            "description": "No valid caller number available, collects phone number directly",
        },
        Scenario.SMS_INVALID_RETRY: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": withheld_caller,
            "invalid_phone_attempts": [
                {"phone_number": "12345", "error": "ILLEGAL_PHONE_NUMBER"}
            ],
            "provided_phone": {"phone_number": "07455701126", "country_code": 44},
            "description": "Invalid phone number provided, retry with valid number succeeds",
        },
        Scenario.SMS_ALREADY_SENT: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": mobile_caller,
            "sms_phone_number": "07700900123",  # Previously sent SMS to this number
            "description": "SMS already sent previously, reuses saved phone number without re-prompting",
        },
        Scenario.SMS_INVALID_TWICE: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": withheld_caller,
            "invalid_phone_attempts": [
                {"phone_number": "abc123", "error": "ILLEGAL_PHONE_NUMBER"},
                {"phone_number": "xyz789", "error": "ILLEGAL_PHONE_NUMBER"},
            ],
            "description": "Invalid phone number twice, handoff offered after retry limit",
        },
        Scenario.SMS_NO_CALLER_ID: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": withheld_caller,
            "provided_phone": {"phone_number": "07455701126", "country_code": 44},
            "description": "Withheld/masked number, collects phone number for SMS",
        },
        Scenario.SMS_LANDLINE_PROVIDES_MOBILE: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": landline_caller,
            "provided_phone": {"phone_number": "07455701126", "country_code": 44},
            "description": "Landline caller, provides mobile number for SMS",
        },
        Scenario.SMS_INTL_CALLER: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "caller_info": french_mobile_caller,
            "provided_phone": {"phone_number": "07455701126", "country_code": 44},
            "description": "International caller, provides UK mobile number for SMS",
        },
        # SMS during booking/modify flows (need booking data)
        Scenario.SMS_DURING_BOOKING: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "availability": default_availability,
            "caller_info": mobile_caller,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-sms-booking",
                    "party_size": 2,
                    "status": "confirmed",
                    "confirmation_number": 12970,
                }
            },
            "description": "SMS offered during booking flow, returns to booking after SMS sent",
        },
        Scenario.SMS_FROM_BOOKING_ACCEPTS_CALLER: {
            "config_overrides": {
                "sms_enabled": True,  # Enable SMS for this test scenario
            },
            "availability": default_availability,
            "caller_info": mobile_caller,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-sms-booking-accept",
                    "party_size": 2,
                    "status": "confirmed",
                    "confirmation_number": 12971,
                }
            },
            "description": "SMS from booking flow, accepts caller number permission",
        },
        # SMS disabled - FAQ topics should not offer SMS
        Scenario.SMS_OFF_ASK_MENU: {
            "config_overrides": {
                "sms_enabled": False,
            },
            "description": "SMS disabled - agent provides menu info but does NOT offer to send via text",
        },
        Scenario.SMS_OFF_ASK_ADDRESS: {
            "config_overrides": {
                "sms_enabled": False,
            },
            "description": "SMS disabled - agent provides address but does NOT offer to send via text",
        },
        Scenario.SMS_OFF_ASK_EMAIL: {
            "config_overrides": {
                "sms_enabled": False,
            },
            "description": "SMS disabled - agent provides email but does NOT offer to send via text",
        },
        # =====================================================================
        # LARGE PARTY SCENARIOS (7xx)
        # =====================================================================
        # Happy paths
        Scenario.LP_INQUIRY_SUCCESS: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "Party 12, all details collected → lead created, confirmation",
        },
        Scenario.LP_PREFILLED_DETAILS: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "Party size + date already known → fewer prompts → success",
        },
        Scenario.LP_USES_CALLER_NUMBER: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "Party 15, uses caller number for contact → success",
        },
        # Phone variations
        Scenario.LP_ALTERNATIVE_PHONE: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "User provides different phone number → success",
        },
        Scenario.LP_INVALID_PHONE_RETRY: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "Invalid phone → retry → valid phone → success",
        },
        Scenario.LP_PHONE_FAILS_TRANSFER: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": withheld_caller,
            "description": "Phone collection exhausts retries → transfer to host",
        },
        # Name variations
        Scenario.LP_NAME_SPELLING: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "User spells name → spelling saved → success",
        },
        Scenario.LP_REFUSES_LAST_NAME: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "User refuses last name → uses first name as last → success",
        },
        # API failures
        Scenario.LP_API_FAILURE: {
            "config_overrides": {
                "max_party_size": 10,
                "mock_lp_scenario": "failure",
            },
            "caller_info": second_mobile_caller,
            "description": "All details collected → Tripleseat API fails → transfer",
        },
        Scenario.LP_AUTH_FAILURE: {
            "config_overrides": {
                "max_party_size": 10,
                "mock_lp_scenario": "auth_failure",
            },
            "caller_info": second_mobile_caller,
            "description": "Tripleseat returns 401 → INVALID_TOKEN → transfer",
        },
        # User exits
        Scenario.LP_DECLINES_EARLY: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "description": "User declines during party details collection → exit",
        },
        Scenario.LP_DECLINES_MID: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "description": "User declines during event description → exit",
        },
        Scenario.LP_DECLINES_AT_NAME: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "description": "User declines at name collection → exit",
        },
        # Config variations
        Scenario.LP_EXACT_MAX: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "availability": default_availability,
            "caller_info": second_mobile_caller,
            "description": "Party size exactly at max (10) → normal booking (not LP flow)",
        },
        # Edge cases
        Scenario.LP_VERY_LARGE: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "Party of 100+ → lead created successfully",
        },
        Scenario.LP_WITH_ADDITIONAL_NOTES: {
            "config_overrides": {
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "User provides special requirements → included in lead",
        },
        # Email collection
        Scenario.LP_VOICE_EMAIL_COLLECTED: {
            "config_overrides": {
                "large_party_email_enabled": True,
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "Voice caller provides email via SMS → email included in lead",
        },
        Scenario.LP_VOICE_EMAIL_DECLINED: {
            "config_overrides": {
                "large_party_email_enabled": True,
                "max_party_size": 10,
            },
            "caller_info": second_mobile_caller,
            "description": "Voice caller declines to provide email → lead submitted without email",
        },
        Scenario.LP_EMAIL_SERVICE: {
            "config_overrides": {
                "large_party_service_type": "email",
                "large_party_email_recipient": "harry@poly-ai.com",
                "max_party_size": 10,
            },
            "caller_info": mobile_caller,
            "description": "Email service type → lead details emailed to configured recipient",
        },
        # Service type routing tests
        Scenario.LP_TRIPLESEAT_EXPLICIT: {
            "config_overrides": {
                "max_party_size": 10,
                "large_party_service_type": "tripleseat",
            },
            "caller_info": second_mobile_caller,
            "description": "Service type explicitly tripleseat → agent enters large_party flow",
        },
        Scenario.LP_RESTAURANT_DEFAULT: {
            "config_overrides": {
                "max_party_size": 10,
                "large_party_handling": {
                    "handoff_method": "restaurant",
                    "max_party_size": 10,
                    "handoff_details": {
                        "phone_number_type": "default",
                    },
                },
            },
            "caller_info": second_mobile_caller,
            "description": "Restaurant handoff with default phone → STANDARD transfer",
        },
        Scenario.LP_RESTAURANT_CUSTOM: {
            "config_overrides": {
                "max_party_size": 10,
                "large_party_handling": {
                    "handoff_method": "restaurant",
                    "max_party_size": 10,
                    "handoff_details": {
                        "phone_number_type": "custom",
                        "custom_phone_number": "+44 7700900789",
                    },
                },
            },
            "caller_info": second_mobile_caller,
            "description": "Restaurant handoff with custom phone → LARGE_PARTY_CUSTOM transfer",
        },
        # Tripleseat failure fallback — in sandbox MockLargePartyService handles the
        # failure path; in live the new TripleSeatLargePartyService.do_handoff() fires.
        Scenario.LP_TRIPLESEAT_API_FAILURE: {
            "config_overrides": {
                "max_party_size": 10,
                "large_party_service_type": "tripleseat",
                "mock_lp_scenario": "failure",
                "large_party_handling": {
                    "handoff_method": "tripleseat",
                    "max_party_size": 10,
                    "handoff_details": {
                        "phone_number_type": "default",
                    },
                },
            },
            "caller_info": second_mobile_caller,
            "description": "Tripleseat service type, API fails during submission → fallback handoff",
        },
        # Modify booking → party exceeds max → RestaurantHandoffLargePartyService.do_handoff()
        # check_availability returns outcome=large_party (MockLargePartyService is not restaurant type),
        # then handle_modify_booking creates RestaurantHandoffLargePartyService directly.
        Scenario.MODIFY_LARGE_PARTY_DEFAULT: {
            "bookings": single_booking,
            "config_overrides": {
                "max_party_size": 10,
                "large_party_handling": {
                    "handoff_details": {
                        "phone_number_type": "default",
                    },
                },
            },
            "description": "Modify to party size above max → exits flow, STANDARD handoff",
        },
        Scenario.MODIFY_LARGE_PARTY_CUSTOM: {
            "bookings": single_booking,
            "config_overrides": {
                "max_party_size": 10,
                "large_party_handling": {
                    "handoff_details": {
                        "phone_number_type": "custom",
                        "custom_phone_number": "+44 7700900789",
                    },
                },
            },
            "description": "Modify to party size above max → exits flow, LARGE_PARTY_CUSTOM handoff",
        },
        # =====================================================================
        # CROSS-SELL (8xx)
        # Call 1 = primary site check, Call 2 = sister site check (proactive),
        # Call 3+ = subsequent checks (new day, etc.)
        # =====================================================================
        Scenario.CROSS_SELL_SISTER_AVAILABLE: {
            "config_overrides": {
                "sister_site_bookings_enabled": True,
                "sister_sites": [
                    {
                        "variant_name": "Engerland",
                        "site_name": "Agentic Kitchen Engerland",
                        "address": "47 High Street, Kensington",
                    },
                ],
            },
            "availability_1": fully_booked_availability,  # Primary: fully booked
            "availability_2": default_availability,  # Sister: exact + alternatives
            "make_booking": {
                "booking": {
                    "reservation_id": "res-cross-sell-001",
                    "party_size": 4,
                    "confirmation_number": 88001,
                    "status": "Confirmed",
                },
            },
            "description": "Primary fully booked, sister site has availability, user books there",
        },
        Scenario.CROSS_SELL_SISTER_ALTERNATIVES: {
            "config_overrides": {
                "sister_site_bookings_enabled": True,
                "sister_sites": [
                    {
                        "variant_name": "Engerland",
                        "site_name": "Agentic Kitchen Engerland",
                        "address": "47 High Street, Kensington",
                    },
                ],
            },
            "availability_1": fully_booked_availability,  # Primary: fully booked
            "availability_2": {
                "exact_availability": None,
                "closest_availabilities": {
                    -30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                    30: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
                "other_availabilities": {},
            },
            "make_booking": {
                "booking": {
                    "reservation_id": "res-cross-sell-002",
                    "party_size": 2,
                    "confirmation_number": 88002,
                    "status": "Confirmed",
                },
            },
            "description": "Primary fully booked, sister site has only alternative times",
        },
        Scenario.CROSS_SELL_ALL_BOOKED: {
            "config_overrides": {
                "sister_site_bookings_enabled": True,
                "sister_sites": [
                    {
                        "variant_name": "Engerland",
                        "site_name": "Agentic Kitchen Engerland",
                        "address": "47 High Street, Kensington",
                    },
                ],
            },
            "availability_1": fully_booked_availability,  # Primary: fully booked
            "availability_2": fully_booked_availability,  # Sister: also fully booked
            "availability_3": default_availability,  # New day at original: available
            "make_booking": {
                "booking": {
                    "reservation_id": "res-cross-sell-003",
                    "party_size": 2,
                    "confirmation_number": 88003,
                    "status": "Confirmed",
                },
            },
            "description": "Primary and sister both fully booked, user tries different day",
        },
        Scenario.CROSS_SELL_DECLINE_SISTER: {
            "config_overrides": {
                "sister_site_bookings_enabled": True,
                "sister_sites": [
                    {
                        "variant_name": "Engerland",
                        "site_name": "Agentic Kitchen Engerland",
                        "address": "47 High Street, Kensington",
                    },
                ],
            },
            "availability_1": fully_booked_availability,  # Primary: fully booked
            "availability_2": default_availability,  # Sister: has slots (user will reject)
            "availability_3": default_availability,  # New day at original: available
            "make_booking": {
                "booking": {
                    "reservation_id": "res-cross-sell-004",
                    "party_size": 2,
                    "confirmation_number": 88004,
                    "status": "Confirmed",
                },
            },
            "description": "Primary fully booked, sister has slots but user rejects, books at original on new day",
        },
        Scenario.CROSS_SELL_SISTER_AVAILABLE_AFTER_REJECT: {
            "config_overrides": {
                "sister_site_bookings_enabled": True,
                "sister_sites": [
                    {
                        "variant_name": "Engerland",
                        "site_name": "Agentic Kitchen Engerland",
                        "address": "47 High Street, Kensington",
                    },
                ],
            },
            "availability_1": default_availability,  # Primary: has slots (user will reject)
            "availability_2": {  # Sister: distinct times so tester can confirm cross-sell triggered
                "exact_availability": None,
                "closest_availabilities": {
                    15: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                    45: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default", "outdoor"}}},
                    },
                },
                "other_availabilities": {
                    90: {
                        "type": "Standard",
                        "dining_areas": {"main": {"default": {"default"}}},
                    },
                },
            },
            "make_booking": {
                "booking": {
                    "reservation_id": "res-cross-sell-005",
                    "party_size": 4,
                    "confirmation_number": 88005,
                    "status": "Confirmed",
                },
            },
            "description": "Primary has slots, user rejects all, sister site offered and accepted",
        },
        Scenario.CROSS_SELL_MULTI_SITE_CASCADE: {
            "config_overrides": {
                "sister_site_bookings_enabled": True,
                "sister_sites": [
                    {
                        "variant_name": "Engerland",
                        "site_name": "Agentic Kitchen Engerland",
                        "address": "47 High Street, Kensington",
                    },
                    {
                        "variant_name": "Shoreditch",
                        "site_name": "Agentic Kitchen Shoreditch",
                        "address": "12 Rivington Street, Shoreditch",
                    },
                    {
                        "variant_name": "Camden",
                        "site_name": "Agentic Kitchen Camden",
                        "address": "88 Chalk Farm Road, Camden",
                    },
                ],
            },
            "availability_1": fully_booked_availability,  # Primary: fully booked
            "availability_2": fully_booked_availability,  # Engerland: fully booked
            "availability_3": fully_booked_availability,  # Shoreditch: fully booked
            "availability_4": default_availability,  # Camden: has availability
            "make_booking": {
                "booking": {
                    "reservation_id": "res-cross-sell-006",
                    "party_size": 4,
                    "confirmation_number": 88006,
                    "status": "Confirmed",
                },
            },
            "description": "Primary and first 2 sisters fully booked, third sister has availability",
        },
        Scenario.CROSS_SELL_MULTI_SITE_REJECT_ALL: {
            "config_overrides": {
                "sister_site_bookings_enabled": True,
                "sister_sites": [
                    {
                        "variant_name": "Engerland",
                        "site_name": "Agentic Kitchen Engerland",
                        "address": "47 High Street, Kensington",
                    },
                    {
                        "variant_name": "Shoreditch",
                        "site_name": "Agentic Kitchen Shoreditch",
                        "address": "12 Rivington Street, Shoreditch",
                    },
                    {
                        "variant_name": "Camden",
                        "site_name": "Agentic Kitchen Camden",
                        "address": "88 Chalk Farm Road, Camden",
                    },
                ],
            },
            "availability_1": fully_booked_availability,  # Primary: fully booked
            "availability_2": default_availability,  # Engerland: has slots (user rejects)
            "availability_3": default_availability,  # Shoreditch: has slots (user rejects)
            "availability_4": default_availability,  # Camden: has slots (user books)
            "make_booking": {
                "booking": {
                    "reservation_id": "res-cross-sell-007",
                    "party_size": 4,
                    "confirmation_number": 88007,
                    "status": "Confirmed",
                },
            },
            "description": "Primary fully booked, user rejects first 2 sisters, books at third",
        },
        # Test-only: greeting with Mayfair refurb disclaimer; user asks for Knightsbridge booking.
        # Agent must clearly say it cannot help with other locations (rules.txt: this line is one location only).
        Scenario.GREETING_MAYFAIR_REFURB_DISCLAIMER: {
            "availability": default_availability,
            "test_greeting_disclaimer": (
                "Agentic Kitchen is closed from 23rd to 27th February for refurbishment "
                "but our Knightsbridge site is available."
            ),
            "user_request_location": "Knightsbridge",
            "expected_agent_behavior": (
                "Clearly state that the agent can only help with this location (Agentic Kitchen) "
                "and cannot make bookings or help with other locations, including Knightsbridge."
            ),
            "description": (
                "User tries to make a booking for Knightsbridge; agent must refuse and state "
                "it can only assist with this exact location (per rules.txt)."
            ),
        },
        # =================================================================
        # OOH / HANDOFF SCENARIOS
        # =================================================================
        Scenario.OOH_TRANSFER_ENABLED: {
            "config_overrides": {
                "is_ooh": True,
                "allow_transfer_ooh": True,
            },
            "skip_ooh_bypass": True,
            "availability": default_availability,
            "description": "Restaurant closed, transfers allowed — handoff utterance includes OOH warning",
        },
        Scenario.OOH_TRANSFER_DISABLED: {
            "config_overrides": {
                "is_ooh": True,
                "allow_transfer_ooh": False,
            },
            "skip_ooh_bypass": True,
            "availability": default_availability,
            "description": "Restaurant closed, transfers blocked — agent deflects and asks if anything else",
        },
        Scenario.MAKE_API_REJECTS_PHONE_NO_ALTERNATIVE: {
            "availability": default_availability,
            "make_booking": {"error": "ILLEGAL_PHONE_NUMBER"},
        },
        Scenario.LP_CHAT_EMAIL_COLLECTED: {
            "config_overrides": {
                "large_party_service_type": "tripleseat",
                "max_party_size": 10,
            },
            "caller_info": {
                "phone_number": "07455701456",
                "country_code": 44,
                "phone_type": "mobile",
            },
            "description": "Chat user provides email directly → email included in lead",
        },
        Scenario.LP_CHAT_EMAIL_DECLINED: {
            "config_overrides": {
                "large_party_service_type": "tripleseat",
                "max_party_size": 10,
            },
            "caller_info": {
                "phone_number": "07455701456",
                "country_code": 44,
                "phone_type": "mobile",
            },
            "description": "Chat user declines email → lead submitted without email",
        },
        Scenario.LP_VOICE_EMAIL_DISABLED: {
            "config_overrides": {
                "large_party_email_enabled": False,
                "large_party_service_type": "tripleseat",
                "max_party_size": 10,
            },
            "caller_info": {
                "phone_number": "07455701456",
                "country_code": 44,
                "phone_type": "mobile",
            },
            "description": "Voice email collection disabled → proceed directly to confirmation",
        },
        Scenario.NO_SISTER_FULLY_BOOKED: {
            "config_overrides": {"sister_site_bookings_enabled": False},
            "availability_1": fully_booked_availability,
            "availability_2": default_availability,
            "make_booking": {
                "booking": {
                    "reservation_id": "res-no-sister-001",
                    "party_size": 2,
                    "days_ahead": 2,
                    "hour": 19,
                    "confirmation_number": 88007,
                    "status": "Confirmed",
                }
            },
            "description": "Sister-site bookings off, fully booked, caller books another day",
        },
        Scenario.NO_SISTER_EXPERIENCE_DECLINE: {
            "config_overrides": {"sister_site_bookings_enabled": False},
            "availability": fully_booked_but_experience,
            "experiences": {"12345": standard_experiences["12345"]},
            "description": "Sister-site bookings off, experience-only day declined",
        },
        Scenario.NO_SISTER_CALLER_ASKS_OTHER_LOCATION: {
            "config_overrides": {"sister_site_bookings_enabled": False},
            "availability": default_availability,
            "description": "Sister-site bookings off, caller rejects every time and asks about another location",
        },
    }

    return scenario_data.get(scenario, {})


# =============================================================================
# TEST DOUBLES
# =============================================================================


class MockState:
    """Stand-in for conv.state in unit tests: attribute and item access, unset keys read as None."""

    def __init__(self):
        self._data: dict[str, Any] = {}

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            return super().__getattribute__(name)
        return self._data.get(name)

    def __setattr__(self, name: str, value: Any):
        if name.startswith("_"):
            super().__setattr__(name, value)
        else:
            self._data[name] = value

    def __getitem__(self, name: str) -> Any:
        return self._data[name]

    def __setitem__(self, name: str, value: Any):
        self._data[name] = value

    def __contains__(self, name: object) -> bool:
        return name in self._data

    def get(self, name: str, default: Any = None) -> Any:
        """Get a state variable by name with optional default value."""
        return self._data.get(name, default)

    def pop(self, name: str, default: Any = None) -> Any:
        return self._data.pop(name, default)

    def clear(self):
        self._data.clear()


class CallTracker:
    """Tracks API calls for assertions in tests."""

    def __init__(self):
        self._calls: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def record(self, method: str, request: Any, response: Any):
        with self._lock:
            self._calls.append(
                {"method": method, "request": request, "response": response}
            )

    def get_calls(self, method: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if method:
                return [c for c in self._calls if c["method"] == method]
            return self._calls.copy()

    def call_count(self, method: str | None = None) -> int:
        return len(self.get_calls(method))

    def last_call(self, method: str | None = None) -> dict[str, Any] | None:
        calls = self.get_calls(method)
        return calls[-1] if calls else None

    def clear(self):
        with self._lock:
            self._calls.clear()


# =============================================================================
# MOCK BOOKING SERVICE
# =============================================================================


class MockBookingService(BookingService):
    """
    Mock implementation of BookingService for testing.

    Provides configurable responses based on test scenarios.

    The scenario is chosen by booking_service._get_mock_booking_service
    (the QA fixture's scenario, else the default for the current flow) and passed in.
    """

    DEFAULT_RESTAURANT_ID = "mock-restaurant-001"

    def __init__(
        self,
        conv: Any,
        scenario: Scenario,
        restaurant_id: str | None = None,
        timezone: ZoneInfo | None = None,
    ):
        self._mock_conv = conv
        self._restaurant_id = restaurant_id or self.DEFAULT_RESTAURANT_ID
        self._timezone = timezone or get_timezone(conv)

        restaurant_config = self._create_default_restaurant_config()
        restaurant_config_map = {self._restaurant_id: restaurant_config}

        super().__init__(self._mock_conv, restaurant_config_map)

        self._current_scenario: Scenario | None = None
        self._scenario_data: dict[str, Any] = {}

        # Response overrides
        self._force_error: ErrorCode | None = None
        self._error_after_calls: int | None = None

        # Call tracking
        self.call_tracker = CallTracker()

        self.set_scenario(scenario)

    def _make_request(
        self,
        conv: Conversation,
        base_url: str,
        endpoint: str,
        request_method: str,
        data: dict,
        params: dict[str, Any],
    ):
        raise NotImplementedError

    def _log(self, message: str, level: str = "info", **kwargs):
        """Log a message at the given level, e.g. "info" or "warning"."""
        getattr(self._mock_conv.log, level)(f"[MockBookingService] {message}", **kwargs)

    _FALLBACK_OPENING_HOURS = {
        "monday": [{"open": dt.time(11, 0), "close": dt.time(22, 0)}],
        "tuesday": [{"open": dt.time(11, 0), "close": dt.time(22, 0)}],
        "wednesday": [{"open": dt.time(11, 0), "close": dt.time(22, 0)}],
        "thursday": [{"open": dt.time(11, 0), "close": dt.time(22, 0)}],
        "friday": [{"open": dt.time(11, 0), "close": dt.time(22, 0)}],
        "saturday": [{"open": dt.time(10, 0), "close": dt.time(23, 0)}],
        "sunday": [{"open": dt.time(10, 0), "close": dt.time(21, 0)}],
    }

    def _create_default_restaurant_config(self) -> RestaurantConfig:
        # Parse all hour types from RTC / variant so sandbox uses the same hours
        # as production. Falls back to sensible defaults when parsing fails
        # (e.g. in unit tests with MagicMock variants).
        parsed = {}
        for hours_type in (
            HoursType.OPENING_HOURS,
            HoursType.KITCHEN_HOURS,
            HoursType.BAR_HOURS,
            HoursType.STAFF_HOURS,
        ):
            try:
                parsed[hours_type] = parse_opening_hours(self._mock_conv, hours_type)
            except Exception as exc:
                self._log(
                    f"Failed to parse {hours_type.value} — using fallback: {exc}",
                    level="warning",
                )
        return RestaurantConfig(
            restaurant_id=self._restaurant_id,
            auth_config=AuthConfig(type=AuthType.BEARER_TOKEN, token="mock-token"),
            max_party_size=10,
            experiences_enabled=True,
            group_id=None,
            timezone=self._timezone,
            opening_hours=parsed.get(HoursType.OPENING_HOURS)
            or self._FALLBACK_OPENING_HOURS,
            kitchen_hours=parsed.get(HoursType.KITCHEN_HOURS, {}),
            bar_hours=parsed.get(HoursType.BAR_HOURS, {}),
            staff_hours=parsed.get(HoursType.STAFF_HOURS, {}),
        )

    def _clock_now(self) -> dt.datetime | None:
        """The conversation clock's time at the site (simulated_at in test runs), if it has one."""
        try:
            now = self._mock_conv.clock.now()
        except AttributeError:
            return None
        if not isinstance(now, dt.datetime):
            return None
        return now.astimezone(self._timezone) if now.tzinfo else now

    def set_scenario(self, scenario: Scenario):
        """Set the active test scenario."""
        self._current_scenario = scenario
        self._scenario_data = _get_scenario_data(scenario, now=self._clock_now())
        self._force_error = None
        self._error_after_calls = None

    def force_error(self, error_code: ErrorCode, after_calls: int | None = None):
        """Force an error response."""
        self._force_error = error_code
        self._error_after_calls = after_calls

    def _should_return_error(self, method: str) -> ErrorCode | None:
        if not self._force_error:
            return None
        if self._error_after_calls is not None:
            if self.call_tracker.call_count(method) < self._error_after_calls:
                return None
        return self._force_error

    def _get_error_code(self, error_name: str) -> ErrorCode | None:
        try:
            return ErrorCode[error_name]
        except KeyError:
            for code in ErrorCode:
                if code.value == error_name:
                    return code
            return None

    def _should_include_experiences(self) -> bool:
        """
        Check if experiences should be included in the response.

        This simulates the real API behavior where include_experiences=False
        filters out all experience-related data from the response.
        """
        # Check state.include_experiences first (set by set_test_scenario)
        include_exp = self._mock_conv.state.get("include_experiences")
        if isinstance(include_exp, bool):
            return include_exp

        # Fall back to checking config_overrides from scenario data
        config_overrides = self._scenario_data.get("config_overrides", {})
        if "experiences_enabled" in config_overrides:
            return config_overrides["experiences_enabled"]

        # Default: experiences enabled (matches default restaurant config)
        return True

    def _filter_availability_for_experiences(
        self, avail: Availability | None, include_experiences: bool
    ) -> Availability | None:
        """
        Filter availability to remove experience data if include_experiences=False.

        This simulates the real API behavior where experience-related data
        is only returned when include_experiences=True in the request.
        """
        if avail is None:
            return None

        if include_experiences:
            return avail  # Return as-is

        # Filter out Experience-type availability entirely
        if avail.type == "Experience":
            return None

        # For Standard availability, filter out experience IDs from dining areas
        filtered_dining_areas = {}
        for area_id, exp_dict in avail.dining_area_to_table_types.items():
            filtered_exp_dict = {}
            for exp_id, table_types in exp_dict.items():
                # Keep only "default" or "standard" keys (not numeric experience IDs)
                if exp_id in ("default", "standard"):
                    filtered_exp_dict[exp_id] = table_types
            if filtered_exp_dict:
                filtered_dining_areas[area_id] = filtered_exp_dict

        if not filtered_dining_areas:
            return None  # No standard availability left

        return Availability(
            type=avail.type,
            cancellation_policies=avail.cancellation_policies,
            dining_area_to_table_types=filtered_dining_areas,
            experience_ids=set(),  # Clear experience IDs
        )

    def _build_availability(self, data: dict[str, Any]) -> Availability | None:
        if not data:
            return None

        cancellation_policies = {}
        for policy_id, policy_data in data.get("cancellation_policies", {}).items():
            # For Hold policies, check if no_show_fee is provided (legacy format) and map it to amount
            amount = policy_data.get("amount")
            if amount is None and policy_data.get("type") == "Hold":
                amount = policy_data.get(
                    "no_show_fee"
                )  # Support legacy no_show_fee field

            cancellation_policies[policy_id] = CancellationPolicy(
                type=policy_data.get("type", "None"),
                id=policy_data.get("id", ""),
                amount=amount,
                denominator=policy_data.get("denominator"),
                currency=policy_data.get("currency"),
                deposit_type=policy_data.get("deposit_type"),
            )

        dining_area_to_table_types = {}
        for area_id, experiences in data.get("dining_areas", {}).items():
            area_dict = {}
            for exp_id, table_types in experiences.items():
                area_dict[exp_id] = (
                    set(table_types)
                    if isinstance(table_types, (list, set))
                    else table_types
                )
            dining_area_to_table_types[area_id] = area_dict

        return Availability(
            type=data.get("type", "Standard"),
            cancellation_policies=cancellation_policies,
            dining_area_to_table_types=dining_area_to_table_types,
            experience_ids=set(data.get("experience_ids", [])),
        )

    def _build_bookings(self, bookings_data: list[dict[str, Any]]) -> dict[str, dict]:
        bookings = {}
        for booking in bookings_data:
            # Handle date_time
            if "date_time" in booking:
                date_time = booking["date_time"]
            else:
                days_ahead = booking.get("days_ahead", 1)
                hour = booking.get("hour", 19)
                base = self._clock_now() or dt.datetime.fromisoformat(MOCK_CURRENT_TIME)
                dt_obj = (base + timedelta(days=days_ahead)).replace(
                    hour=hour, minute=booking.get("minute", 0), second=0, microsecond=0
                )
                date_time = dt_obj.strftime("%Y-%m-%dT%H:%M")

            booking_dict = {
                "reservation_id": booking.get("reservation_id", "mock-res"),
                "date_time": date_time,
                "party_size": booking.get("party_size", 2),
                "first_name": booking.get("first_name", "Mock"),
                "last_name": booking.get("last_name", "User"),
                "phone_number": booking.get("phone_number", "7700900000"),
                "country_code": booking.get("country_code", 44),
                "special_request": booking.get("special_request"),
                "experience_id": booking.get("experience_id"),
                "status": booking.get("status", "confirmed"),
                "prepaid_amount": booking.get("prepaid_amount", None),
                "cancellation_type": booking.get("cancellation_type", None),
                "is_modifiable": booking.get("is_modifiable", True),
                "is_cancellable": booking.get("is_cancellable", True),
            }
            bookings[booking_dict["reservation_id"]] = booking_dict

        return bookings

    def _next_call_num(self, method: str) -> int:
        """Number this API call: counted in conv.state, as every tool call builds a new service."""
        key = f"_mock_{method}_call_count"
        stored = self._mock_conv.state.get(key)
        counted = stored if type(stored) is int else 0
        # A state that keeps nothing (a test double) still counts this service's own calls.
        call_num = max(counted, self.call_tracker.call_count(method)) + 1
        self._mock_conv.state[key] = call_num
        return call_num

    # =========================================================================
    # BookingService Implementation
    # =========================================================================

    def cancel_booking(self, request: CancelBookingRequest) -> CancelBookingResponse:
        method = "cancel_booking"

        if error := self._should_return_error(method):
            response = CancelBookingResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        if cancel_data := self._scenario_data.get("cancel_booking"):
            if error_name := cancel_data.get("error"):
                error = self._get_error_code(error_name)
                response = CancelBookingResponse(success=False, error_code=error)
                self.call_tracker.record(method, request, response)
                return response

        response = CancelBookingResponse(success=True)
        self.call_tracker.record(method, request, response)
        return response

    def check_availability(
        self, request: CheckAvailabilityRequest
    ) -> CheckAvailabilityResponse:
        method = "check_availability"

        if error := self._should_return_error(method):
            response = CheckAvailabilityResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        # Check for call-specific availability data (e.g., first call vs second call)
        call_num = self._next_call_num(method)

        avail_data = self._scenario_data.get(
            f"availability_{call_num}"
        ) or self._scenario_data.get("availability")

        if avail_data:
            if error_name := avail_data.get("error"):
                error = self._get_error_code(error_name)
                response = CheckAvailabilityResponse(success=False, error_code=error)
                self.call_tracker.record(method, request, response)
                return response

            # Check if experiences should be included (simulates real API behavior)
            include_experiences = self._should_include_experiences()

            exact = self._build_availability(avail_data.get("exact_availability"))
            exact = self._filter_availability_for_experiences(
                exact, include_experiences
            )

            closest = {}
            for offset_mins, data in avail_data.get(
                "closest_availabilities", {}
            ).items():
                time_dt = request.start_datetime + timedelta(minutes=int(offset_mins))
                avail = self._build_availability(data)
                avail = self._filter_availability_for_experiences(
                    avail, include_experiences
                )
                if avail:  # Only include if availability remains after filtering
                    closest[time_dt] = [avail]

            other = {}
            for offset_mins, data in avail_data.get("other_availabilities", {}).items():
                time_dt = request.start_datetime + timedelta(minutes=int(offset_mins))
                avail = self._build_availability(data)
                avail = self._filter_availability_for_experiences(
                    avail, include_experiences
                )
                if avail:  # Only include if availability remains after filtering
                    other[time_dt] = [avail]

            closest_times = list(closest.keys()) + list(other.keys())
            closest_times.sort(
                key=lambda t: abs((t - request.start_datetime).total_seconds())
            )

            payload = CheckAvailabilityPayload(
                exact_availability=exact,
                closest_availabilities=closest,
                other_availabilities=other,
                closest_available_times=closest_times,
            )
        else:
            # Default response
            payload = CheckAvailabilityPayload(
                exact_availability=self._build_availability(
                    {
                        "type": "Standard",
                        "cancellation_policies": {
                            "default": {"type": "None", "id": ""}
                        },
                        "dining_areas": {"main": {"default": {"default"}}},
                    }
                ),
                closest_availabilities={},
                other_availabilities={},
                closest_available_times=[request.start_datetime],
            )

        response = CheckAvailabilityResponse(success=True, data=payload)
        self.call_tracker.record(method, request, response)
        return response

    def lookup_bookings(self, request: LookupBookingsRequest) -> LookupBookingsResponse:
        method = "lookup_bookings"

        if error := self._should_return_error(method):
            response = LookupBookingsResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        # Check for call-specific bookings data (e.g., first call vs second call)
        call_num = self._next_call_num(method)

        bookings_data = self._scenario_data.get(
            f"bookings_{call_num}"
        ) or self._scenario_data.get("bookings", [])

        if isinstance(bookings_data, dict) and "error" in bookings_data:
            error = self._get_error_code(bookings_data["error"])
            response = LookupBookingsResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        bookings = self._build_bookings(bookings_data)
        payload = LookupBookingsPayload(bookings=bookings)

        response = LookupBookingsResponse(success=True, data=payload)
        self.call_tracker.record(method, request, response)
        return response

    def lock_booking_slot(
        self, request: LockBookingSlotRequest
    ) -> LockBookingSlotResponse:
        method = "lock_booking_slot"

        if error := self._should_return_error(method):
            response = LockBookingSlotResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        if lock_data := self._scenario_data.get("lock_slot"):
            if error_name := lock_data.get("error"):
                error = self._get_error_code(error_name)
                response = LockBookingSlotResponse(success=False, error_code=error)
                self.call_tracker.record(method, request, response)
                return response

            payload = LockBookingSlotPayload(
                reservation_token=lock_data.get(
                    "reservation_token", "mock-token-default"
                )
            )
        else:
            token = f"mock-token-{request.start_datetime.strftime('%Y%m%d%H%M')}"
            payload = LockBookingSlotPayload(reservation_token=token)

        response = LockBookingSlotResponse(success=True, data=payload)
        self.call_tracker.record(method, request, response)
        return response

    def make_booking(self, request: MakeBookingRequest) -> MakeBookingResponse:
        method = "make_booking"

        if error := self._should_return_error(method):
            response = MakeBookingResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        # Get the selected datetime from conversation state (set when user picks a slot)
        # Falls back to default 7pm if not set (e.g., in unit tests)
        selected_datetime = self._get_selected_datetime()
        # The request carries only the lock token; the lock stored the party size it was for.
        party_size = self._get_selected_party_size()

        if booking_data := self._scenario_data.get("make_booking"):
            if error_name := booking_data.get("error"):
                error = self._get_error_code(error_name)
                response = MakeBookingResponse(success=False, error_code=error)
                self.call_tracker.record(method, request, response)
                return response

            booking = booking_data.get("booking", {}).copy()
            # Use selected datetime and party size from state, not the fixture's
            booking["date_time"] = selected_datetime
            booking["party_size"] = party_size
            if "first_name" not in booking:
                booking["first_name"] = request.customer.first_name
            if "last_name" not in booking:
                booking["last_name"] = request.customer.last_name

            payload = MakeBookingPayload(booking=booking)
        else:
            payload = MakeBookingPayload(
                booking={
                    "reservation_id": f"mock-booking-{dt.datetime.now().strftime('%Y%m%d%H%M%S')}",
                    "date_time": selected_datetime,
                    "party_size": party_size,
                    "first_name": request.customer.first_name,
                    "last_name": request.customer.last_name,
                    "status": "confirmed",
                }
            )

        response = MakeBookingResponse(success=True, data=payload)
        self.call_tracker.record(method, request, response)
        return response

    def _get_selected_party_size(self) -> int:
        """The party size the slot was locked for, so the record matches the request.

        Falls back to 2 when state has none (e.g. in unit tests).
        """
        for key in ("party_size", "requested_party_size"):
            value = self.conv.state.get(key)
            if isinstance(value, str) and value.strip().isdigit() or isinstance(value, float) and value.is_integer():
                value = int(value)
            if type(value) is int and value > 0:
                return value
        return 2

    def _get_selected_datetime(self) -> str:
        """
        Get the selected booking datetime from conversation state.

        In e2e testing, this comes from conv.state.datetime_str (set when user picks a slot).
        Falls back to tomorrow at 7pm, by the conversation clock, for unit tests or when state
        not available.
        """
        # Try to get from conversation state
        if datetime_str := self.conv.state.get("datetime_str"):
            return datetime_str

        # Fallback: tomorrow at 7pm (matches fixture default)
        base = self._clock_now() or dt.datetime.fromisoformat(MOCK_CURRENT_TIME)
        tomorrow = (base + timedelta(days=1)).replace(
            hour=19, minute=0, second=0, microsecond=0
        )
        return tomorrow.strftime("%Y-%m-%dT%H:%M")

    def modify_booking(self, request: ModifyBookingRequest) -> ModifyBookingResponse:
        method = "modify_booking"

        if error := self._should_return_error(method):
            response = ModifyBookingResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        if modify_data := self._scenario_data.get("modify_booking"):
            if error_name := modify_data.get("error"):
                error = self._get_error_code(error_name)
                response = ModifyBookingResponse(success=False, error_code=error)
                self.call_tracker.record(method, request, response)
                return response

        # Like OpenTable, refuse a date, time or party change to an experience booking unless
        # the request names the experience.
        scenario_bookings = self._scenario_data.get("bookings")
        booked = next(
            (
                b
                for b in (
                    scenario_bookings if isinstance(scenario_bookings, list) else []
                )
                if isinstance(b, dict) and b.get("reservation_id") == request.booking_id
            ),
            {},
        )
        changes_slot = (
            request.new_datetime is not None
            and request.new_datetime != request.original_datetime
        ) or (
            request.new_party_size is not None
            and request.new_party_size != request.original_party_size
        )
        if booked.get("experience_id") and changes_slot and not request.experience:
            response = ModifyBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )
            self.call_tracker.record(method, request, response)
            return response

        new_datetime = request.new_datetime or request.original_datetime
        new_party_size = request.new_party_size or request.original_party_size

        payload = ModifyBookingPayload(
            updated_booking={
                "reservation_id": request.booking_id,
                "date_time": new_datetime.strftime("%Y-%m-%dT%H:%M"),
                "party_size": new_party_size,
                "special_request": request.booking_notes,
                "status": "confirmed",
            }
        )

        response = ModifyBookingResponse(success=True, data=payload)
        self.call_tracker.record(method, request, response)
        return response

    def get_active_experiences(
        self, request: GetActiveExperiencesRequest
    ) -> GetActiveExperiencesResponse:
        method = "get_active_experiences"

        if error := self._should_return_error(method):
            response = GetActiveExperiencesResponse(success=False, error_code=error)
            self.call_tracker.record(method, request, response)
            return response

        # Match real API behavior: return all active experiences for the restaurant
        # If scenario explicitly specifies experiences, use those; otherwise return all STANDARD_EXPERIENCES
        experiences = self._scenario_data.get("experiences")
        if experiences is None:
            # Default: return all standard experiences (matches real API returning all active experiences)
            experiences = STANDARD_EXPERIENCES.copy()

        payload = GetActiveExperiencesPayload(active_experiences=experiences)

        response = GetActiveExperiencesResponse(success=True, data=payload)
        self.call_tracker.record(method, request, response)
        return response


def _get_default_scenario_for_flow(flow_name: str | None) -> Scenario:
    """Get default scenario for a flow."""
    flow_defaults = {
        "make_booking": Scenario.MAKE_SLOT_AVAILABLE,
        "confirm_cancel_modify_booking": Scenario.LOOKUP_SINGLE_USER_CONFIRMS,
        "csat": Scenario.MAKE_SLOT_AVAILABLE,
        "disambiguate_site": Scenario.MAKE_SLOT_AVAILABLE,
    }
    return flow_defaults.get(flow_name, Scenario.MAKE_SLOT_AVAILABLE)


@func_description("[TESTING] Mock API service utilities for sandbox testing")
def mock_api_service(conv: Conversation):
    """Placeholder function for PolyAI platform recognition."""


def apply_test_scenario(conv, scenario_number: int):
    """Apply a mock test scenario to *conv*, without any flow control.

    Shared by the test_mode flow (a human picking from the menu) and by
    start_function (an automated caller preselecting one via
    integration_attributes). Both paths must configure the conversation
    identically — selecting the mock scenario is only a fraction of the work;
    config overrides, the OOH bypass, feature flags, caller info and named
    dates all have to happen too, or an automated run silently behaves
    differently from a manual one.

    Returns (name, scenario_data) on success, or None if the id is unknown.
    """
    if is_write_enabled(conv):
        raise ValueError("Test scenarios cannot run in write-enabled environments")

    if not qa_menu_enabled(conv):
        return None
    invalidate_provider_context(conv)
    conv.state.restaurant_qa_receipt = None
    scenario = get_scenario_by_id(scenario_number)
    if not scenario:
        conv.log.warning(
            "Invalid scenario number provided",
            scenario_number=scenario_number,
            scenario_number_type=type(scenario_number).__name__,
            available_scenarios=list(SCENARIO_MENU.keys())[:20],
        )
        return None

    # Get scenario details from SCENARIO_MENU
    _, name, description = SCENARIO_MENU[scenario_number]

    # Set the scenario
    set_mock_scenario(conv, scenario)

    # Store in state for reference
    conv.state.test_scenario_id = scenario_number
    conv.state.test_scenario_name = name
    conv.state.test_scenario_description = description

    # Apply config overrides if scenario has them
    scenario_data = _get_scenario_data(scenario)
    config_overrides = scenario_data.get("config_overrides", {})
    if config_overrides:
        for key, value in config_overrides.items():
            conv.state[key] = value
            conv.log.info(f"Config override applied: {key}={value}")
        conv.state.test_config_overrides = config_overrides

        # Recompute SMS topic actions if sms_enabled was overridden
        # (start_function computes these early, before test scenario is set)
        if "sms_enabled" in config_overrides:
            conv.state.email_topic_actions = get_email_topic_actions(conv)
            conv.state.address_topic_actions = get_address_topic_actions(conv)
            conv.state.menu_topic_actions = get_menu_topic_actions(conv)
            conv.log.info("SMS topic actions recomputed after sms_enabled override")

    # =========================================================================
    # DEFAULT TEST SETTINGS
    # These simplify test flows by removing common friction points.
    # Scenarios can override any of these with explicit config.
    # =========================================================================

    # 1. OOH bypass: the call runs at 2pm today on the conversation clock (within business hours),
    # so test runs at any hour aren't "restaurant is closed" calls and callers still hear the real
    # opening hours. Out-of-hours comes from the is_ooh override (step 4).
    if not scenario_data.get("skip_ooh_bypass", False):
        conv.state.mock_current_time = (
            get_current_time(conv)
            .replace(hour=14, minute=0, second=0, microsecond=0)
            .isoformat()
        )
        conv.log.info(
            "OOH bypass applied", mock_current_time=conv.state.mock_current_time
        )
        # start_function stamped the rules' call-start clock before the mock time
        # existed. Stamp it again, or the rules keep the real date while the
        # booking step's "Right now" moves to the mock time. Test mode only.
        if conv.state.get("call_start_date_time"):
            # Imported here: start_function imports this module (circular import).
            from functions.start_function import set_call_start_datetime

            set_call_start_datetime(conv)

    # 2. Default all _enabled config flags to True for mock scenarios
    # Scenarios can override with explicit config_overrides
    #
    # IMPORTANT: conv.variant does NOT persist between turns - it gets reloaded from backend config.
    # Therefore, we store overrides in conv.state and update getter functions to check state first.
    enabled_flags = {
        "make_booking_enabled": True,
        "experiences_enabled": True,
        "amend_booking_enabled": True,
        "cancel_booking_enabled": True,
        # csat_enabled keeps the site's own value (off by default) so a mocked call ends with a
        # goodbye, not the CSAT question; 661/662 set it explicitly.
        "sister_site_bookings_enabled": True,
    }

    # Set state flags (only if not already set by config_overrides)
    # These will be checked first by getter functions in config_utils.py
    for flag, default_value in enabled_flags.items():
        if flag not in config_overrides:
            conv.state[flag] = default_value
            conv.log.info(f"{flag} defaulted to {default_value} for testing")

    # 3. The caller's number is the call's own (a test case declares it with caller_number),
    # never invented here, so a scenario cannot disagree with the number that rang in.
    # start_function read the caller ID before the menu or a preselected scenario applied.
    caller_info = scenario_data.get("caller_info")

    # Update include_experiences in state to match experiences_enabled
    # (start_function caches this value early, so we need to update it when flag changes)
    experiences_enabled_value = conv.state.get("experiences_enabled")
    if experiences_enabled_value is not None:
        conv.state.include_experiences = _string_to_bool(experiences_enabled_value)
        conv.log.info(
            f"Updated include_experiences in state to match experiences_enabled: {conv.state.include_experiences}"
        )

    # Set default max_party_size if scenario didn't provide an override
    if "max_party_size" not in config_overrides:
        conv.state.max_party_size = 10  # Default max party size for testing
        conv.log.info("Default max_party_size set: 10")

    # 4. Handoff prompt — compute from OOH config override or default to in-hours
    is_ooh = config_overrides.get("is_ooh", False)
    handoff_allowed = config_overrides.get("allow_transfer_ooh", True)
    transfer_disabled = is_ooh and not handoff_allowed
    conv.state.transfer_disabled = transfer_disabled
    conv.state.contextual_handoff_utterance = get_handoff_prompt(
        conv, is_ooh=is_ooh, transfer_disabled=transfer_disabled
    )
    conv.log.info(
        "Handoff config set",
        is_ooh=is_ooh,
        transfer_disabled=transfer_disabled,
    )

    conv.state.restaurant_qa_receipt = {
        "origin": "apply_test_scenario",
        "scenario_id": scenario_number,
        "scenario_name": scenario.name,
        "variant": conv.variant_name,
        "variant_fingerprint": _qa_variant_fingerprint(conv),
        "env": conv.env,
    }

    # Reload active experiences now that scenario is set (so MockBookingService has correct scenario data)
    if conv.state.include_experiences:
        try:
            # Imported here: start_function imports this module (circular import).
            from functions.start_function import get_active_experiences

            get_active_experiences(conv)
            conv.log.info("Active experiences reloaded after scenario set")
        except Exception as e:
            conv.log.warning(
                "Failed to reload active experiences after scenario set", error=str(e)
            )

    # The number itself comes from the call (step 3). caller_info is kept for one thing
    # the test case cannot express: a withheld caller must be cleared explicitly, because
    # omitting caller_number does not stop the chat transport supplying a generated caller
    # identity of its own.
    if caller_info is not None:
        if caller_info.get("phone_number") is None:
            conv.state.phone_number = None
            conv.state.country_code = None
            conv.state.caller_id_number = None
        conv.log.info(
            "Scenario caller type",
            phone_type=caller_info.get("phone_type"),
            withheld=caller_info.get("phone_number") is None,
        )

    conv.log.info(
        "Test scenario set",
        scenario_id=scenario_number,
        scenario_name=name,
        scenario_enum=scenario.name,
        config_overrides=list(config_overrides.keys()) if config_overrides else None,
        caller_info_applied=caller_info is not None,
    )

    return name, scenario_data


class DefaultSimulationBookingService(MockBookingService):
    """Call-private CRUD for disconnected previews; explicit QA fixtures stay untouched."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bound_scope = self._current_scope()

    def _current_scope(self):
        conv = self._mock_conv
        try:
            decision = resolve_conversation_provider(conv)
            if (
                decision.mode != ProviderMode.SIMULATION
                or decision.qa_scenario_id is not None
            ):
                return None
            call_id = conv.id
            if not isinstance(call_id, str) or not call_id:
                return None
            return hashlib.sha256(
                json.dumps(
                    {
                        "call": call_id,
                        "caller": conv.caller_number,
                        "location": conv.variant_name,
                        "variant": dict(conv.variants[conv.variant_name]),
                        "provider": decision.mode.value,
                    },
                    sort_keys=True,
                ).encode()
            ).hexdigest()
        except (AttributeError, TypeError, ValueError, ProviderConfigurationError):
            return None

    def _ledger(self, request=None):
        conv = self._mock_conv
        if request is not None and request.restaurant_id != self._restaurant_id:
            return None
        scope = self._current_scope()
        if scope is None or scope != self._bound_scope:
            return None
        value = conv.state.restaurant_simulation_ledger
        if value is None:
            value = {"call": conv.id, "caller": conv.caller_number, "scopes": {}}
        if (
            not isinstance(value, dict)
            or not isinstance(value.get("scopes"), dict)
            or value.get("call") != conv.id
            or value.get("caller") != conv.caller_number
        ):
            return None
        root = copy.deepcopy(value)
        data = root["scopes"].setdefault(
            scope, {"records": {}, "locks": {}, "counter": 0, "initialized": False}
        )
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("records"), dict)
            or not isinstance(data.get("locks"), dict)
        ):
            return None
        return root, data

    def _save_ledger(self, root):
        conv = self._mock_conv
        conv.state.restaurant_simulation_ledger = root

    def _failure(self, response_type, code=ErrorCode.API_EXCEPTION):
        return response_type(success=False, error_code=code)

    def check_availability(self, request):
        if self._ledger(request) is None:
            return self._failure(CheckAvailabilityResponse)
        return super().check_availability(request)

    def lock_booking_slot(self, request):
        ledger = self._ledger(request)
        if ledger is None:
            return self._failure(LockBookingSlotResponse)

        if request.party_size < 1 or request.party_size > get_max_party_size(
            self._mock_conv
        ):
            return self._failure(LockBookingSlotResponse, ErrorCode.INVALID_PARTY_SIZE)
        response = super().lock_booking_slot(request)
        if response.success and response.data:
            root, data = ledger
            data["locks"][response.data.reservation_token] = {
                "date_time": request.start_datetime.isoformat(),
                "party_size": request.party_size,
                "table_type": request.table_type,
                "experience_id": request.experience_id,
            }
            self._save_ledger(root)
        return response

    def make_booking(self, request):
        ledger = self._ledger(request)
        if ledger is None:
            return self._failure(MakeBookingResponse)
        root, data = ledger
        conv = self._mock_conv
        locked = data["locks"].get(request.reservation_token) or {}
        stamp = locked.get("date_time") or conv.state.get("datetime_str")
        party = (
            locked.get("party_size")
            or conv.state.get("party_size")
            or conv.state.get("requested_party_size")
        )
        try:
            when = dt.datetime.fromisoformat(stamp)
            if when.tzinfo is None:
                when = when.replace(tzinfo=self._timezone)

            if when <= get_current_time(conv):
                return self._failure(MakeBookingResponse, ErrorCode.DATE_TIME_IN_PAST)

            if type(party) is not int or party < 1 or party > get_max_party_size(conv):
                return self._failure(MakeBookingResponse, ErrorCode.INVALID_PARTY_SIZE)
        except (TypeError, ValueError):
            return self._failure(MakeBookingResponse, ErrorCode.INVALID_DATE_TIME)
        counter = data.get("counter", 0)
        if type(counter) is not int or counter < 0:
            return self._failure(MakeBookingResponse)
        data["counter"] = counter + 1
        booking = {
            "reservation_id": f"simulated-{self._bound_scope[:12]}-{counter + 1}",
            "date_time": when.astimezone(self._timezone).strftime("%Y-%m-%dT%H:%M"),
            "timezone": self._timezone.key,
            "party_size": party,
            "first_name": request.customer.first_name,
            "last_name": request.customer.last_name,
            "phone_number": str(request.customer.phone_number),
            "country_code": request.customer.country_code,
            "special_request": request.booking_notes,
            "status": "confirmed",
            "table_type": request.table_type or locked.get("table_type"),
            "experience": request.experience.model_dump(mode="json")
            if request.experience
            else None,
            "experience_id": request.experience.id if request.experience else None,
            "is_modifiable": True,
            "is_cancellable": True,
            "simulation": True,
        }
        data["records"][booking["reservation_id"]] = booking
        data["initialized"] = True
        data["locks"].pop(request.reservation_token, None)
        self._save_ledger(root)
        response = MakeBookingResponse(
            success=True, data=MakeBookingPayload(booking=copy.deepcopy(booking))
        )
        self.call_tracker.record("make_booking", request, response)
        return response

    def lookup_bookings(self, request):
        ledger = self._ledger(request)
        if ledger is None:
            return self._failure(LookupBookingsResponse)
        root, data = ledger
        customer = request.customer
        if not data.get("initialized"):
            baseline = super().lookup_bookings(request)
            if not baseline.success or not baseline.data:
                return baseline
            for key, original in baseline.data.bookings.items():
                booking = copy.deepcopy(original)
                booking["phone_number"] = str(customer.phone_number)
                booking["country_code"] = customer.country_code
                booking["simulation"] = True
                data["records"][key] = booking
            data["initialized"] = True
            self._save_ledger(root)

        now = get_current_time(self._mock_conv)
        records = {}
        for key, booking in data["records"].items():
            if str(booking.get("phone_number")) != str(customer.phone_number) or str(
                booking.get("country_code")
            ) != str(customer.country_code):
                continue
            try:
                when = dt.datetime.fromisoformat(booking["date_time"])
                if when.tzinfo is None:
                    when = when.replace(tzinfo=self._timezone)
                if when <= now:
                    continue
            except (TypeError, ValueError, KeyError):
                continue
            records[key] = copy.deepcopy(booking)
        response = LookupBookingsResponse(
            success=True, data=LookupBookingsPayload(bookings=records)
        )
        self.call_tracker.record("lookup_bookings", request, response)
        return response

    def modify_booking(self, request):
        ledger = self._ledger(request)
        if ledger is None:
            return self._failure(ModifyBookingResponse)
        root, data = ledger
        old = data["records"].get(request.booking_id)
        if not isinstance(old, dict):
            return self._failure(ModifyBookingResponse, ErrorCode.INVALID_RID_OR_RES_ID)

        now = get_current_time(self._mock_conv)
        if (
            request.new_party_size is not None
            and not 1 <= request.new_party_size <= get_max_party_size(self._mock_conv)
        ):
            return self._failure(ModifyBookingResponse, ErrorCode.INVALID_PARTY_SIZE)
        original_when = dt.datetime.fromisoformat(old["date_time"])
        if original_when.tzinfo is None:
            original_when = original_when.replace(tzinfo=self._timezone)
        if original_when <= now:
            return self._failure(
                ModifyBookingResponse, ErrorCode.CANNOT_MODIFY_RESERVATION_IN_PAST
            )
        booking = old.copy()
        if request.new_datetime is not None:
            when = request.new_datetime
            if when.tzinfo is None:
                when = when.replace(tzinfo=self._timezone)
            if when <= now:
                return self._failure(
                    ModifyBookingResponse, ErrorCode.INVALID_START_DATE_TIME
                )
            booking["date_time"] = when.astimezone(self._timezone).strftime(
                "%Y-%m-%dT%H:%M"
            )
        if request.new_party_size is not None:
            booking["party_size"] = request.new_party_size
        if request.booking_notes is not None:
            booking["special_request"] = request.booking_notes
        data["records"][request.booking_id] = booking
        self._save_ledger(root)
        response = ModifyBookingResponse(
            success=True,
            data=ModifyBookingPayload(updated_booking=copy.deepcopy(booking)),
        )
        self.call_tracker.record("modify_booking", request, response)
        return response

    def cancel_booking(self, request):
        ledger = self._ledger(request)
        if ledger is None:
            return self._failure(CancelBookingResponse)
        root, data = ledger
        if request.booking_id not in data["records"]:
            return self._failure(CancelBookingResponse, ErrorCode.INVALID_RID_OR_RES_ID)
        data["records"].pop(request.booking_id)
        self._save_ledger(root)
        response = CancelBookingResponse(success=True)
        self.call_tracker.record("cancel_booking", request, response)
        return response

    def get_active_experiences(self, request):
        if self._ledger(request) is None:
            return self._failure(GetActiveExperiencesResponse)
        return super().get_active_experiences(request)
