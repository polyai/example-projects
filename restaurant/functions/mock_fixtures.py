"""
Mock Fixtures - Two-Tier Testing Architecture
==============================================

TIER 1: API RESPONSES
---------------------
Raw API response data that matches what OpenTable actually returns.
Used by the API tests (tests/test_api.py and others) to mock _send_request.
The sandbox mock (mock_api_service.py) keeps its own scenario data and does
not read these.

TIER 2: CONVERSATION FLOWS
--------------------------
Compositions of Tier 1 fixtures that describe full conversation paths, kept
as test documentation (tests/test_legacy_fixtures.py checks them).

Usage:
  from functions.mock_fixtures import ApiFixture, get_fixture_data, get_flow_by_id

  # Tier 1: Get raw API response
  fixture = get_fixture_data(ApiFixture.AVAIL_EXACT_SLOT)
  mock_response.json.return_value = fixture.http_response

  # Tier 2: Get conversation flow
  flow = get_flow_by_id(201)
  for step in flow.steps:
      print(step.api_fixture, step.expected_agent_action)
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from datetime import datetime as dt_module
from enum import Enum, auto
from typing import Any

from _gen import *  # <AUTO GENERATED>
from functions.mock_api_service import MOCK_CURRENT_TIME

# =============================================================================
# CANONICAL TEST VALUES
# =============================================================================
# Static identifiers used across all fixtures for deterministic testing.
# Tests can assert on these exact values.

# Lock/booking tokens
CANONICAL_TOKEN = "ABCD1234"

# Booking identifiers
CANONICAL_CONFIRMATION_NUMBER = 123
CANONICAL_RESERVATION_ID = "ABCDEF"

# Lookup booking identifiers (for existing bookings)
CANONICAL_LOOKUP_RESERVATION_ID = "2"
CANONICAL_LOOKUP_CONFIRMATION_NUMBER = 3

# Customer details
CANONICAL_FIRST_NAME = "John"
CANONICAL_LAST_NAME = "Smith"
CANONICAL_PARTY_SIZE = 2


# =============================================================================
# TIER 1: API RESPONSE FIXTURES
# =============================================================================


@dataclass(frozen=True)
class ApiResponseFixture:
    """A single API response fixture with both HTTP and parsed formats."""

    name: str
    description: str = ""

    # Raw HTTP response (what _send_request returns)
    http_response: dict[str, Any] = None
    http_status_ok: bool = True
    http_status_code: int = 200  # HTTP status code for mock response

    # Expected parsed response (what BookingService methods return)
    # This allows unit tests to verify parsing is correct
    expected_success: bool = True
    expected_error_code: str | None = None


class ApiFixture(Enum):
    """
    Tier 1: Deterministic API response fixtures.

    Naming convention: {METHOD}_{RESULT}_{VARIANT}
    - METHOD: AVAIL, LOOKUP, LOCK, BOOK, CANCEL, MODIFY
    - RESULT: What the API returns
    - VARIANT: Optional distinguisher
    """

    # =========================================================================
    # AVAILABILITY - Exact match
    # =========================================================================
    AVAIL_EXACT_SLOT = auto()
    AVAIL_EXACT_OUTDOOR = auto()
    AVAIL_EXACT_BAR = auto()
    AVAIL_EXACT_HIGH_TOP = auto()
    AVAIL_EXACT_COUNTER = auto()
    AVAIL_EXACT_MULTIPLE_TYPES = auto()

    # =========================================================================
    # AVAILABILITY - With deposit/payment
    # =========================================================================
    AVAIL_DEPOSIT_REQUIRED = auto()
    AVAIL_CARD_HOLD_REQUIRED = auto()
    AVAIL_PREPAYMENT_REQUIRED = auto()

    # =========================================================================
    # AVAILABILITY - Alternatives
    # =========================================================================
    AVAIL_CLOSE_ALTERNATIVES = auto()  # -30, +30, +60 min
    AVAIL_SAME_DAY_ONLY = auto()  # 5pm and 9pm only
    AVAIL_FULLY_BOOKED = auto()  # Nothing available

    # =========================================================================
    # AVAILABILITY - Realistic (full responses with surrounding availability)
    # =========================================================================
    AVAIL_REALISTIC_EXACT_WITH_SURROUNDING = auto()  # Exact match + many other times
    AVAIL_REALISTIC_MANY_TABLE_TYPES = auto()  # Many table types available
    AVAIL_REALISTIC_OVERLOADED = auto()  # Tons of availability (clutter test)

    # =========================================================================
    # AVAILABILITY - Experiences
    # =========================================================================
    AVAIL_EXPERIENCE_SINGLE = auto()
    AVAIL_EXPERIENCE_MULTIPLE = auto()
    AVAIL_EXPERIENCE_WITH_PRICES = auto()

    # =========================================================================
    # AVAILABILITY - Errors
    # =========================================================================
    AVAIL_ERROR_CLOSED = auto()
    AVAIL_ERROR_PARTY_TOO_LARGE = auto()
    AVAIL_ERROR_DATE_IN_PAST = auto()
    AVAIL_ERROR_TOO_SOON = auto()
    AVAIL_ERROR_API_EXCEPTION = auto()
    AVAIL_ERROR_INVALID_TOKEN = auto()

    # =========================================================================
    # LOOKUP BOOKINGS
    # =========================================================================
    LOOKUP_NONE = auto()
    LOOKUP_SINGLE = auto()
    LOOKUP_SINGLE_EXPERIENCE = auto()
    LOOKUP_TWO = auto()
    LOOKUP_MULTIPLE = auto()
    LOOKUP_ERROR_INVALID_PHONE = auto()
    LOOKUP_ERROR_API_EXCEPTION = auto()

    # =========================================================================
    # LOCK SLOT
    # =========================================================================
    LOCK_SUCCESS = auto()
    LOCK_ERROR_NO_AVAILABILITY = auto()
    LOCK_ERROR_API_EXCEPTION = auto()

    # =========================================================================
    # MAKE BOOKING (FINALIZE)
    # =========================================================================
    BOOK_SUCCESS = auto()
    BOOK_SUCCESS_WITH_NOTES = auto()
    BOOK_SUCCESS_EXPERIENCE = auto()
    BOOK_ERROR_INVALID_PHONE = auto()
    BOOK_ERROR_NO_AVAILABILITY = auto()
    BOOK_ERROR_MISSING_NAME = auto()
    BOOK_ERROR_API_EXCEPTION = auto()

    # =========================================================================
    # CANCEL BOOKING
    # =========================================================================
    CANCEL_SUCCESS = auto()
    CANCEL_ERROR_REQUIRES_HOST = auto()
    CANCEL_ERROR_NOT_FOUND = auto()
    CANCEL_ERROR_API_EXCEPTION = auto()

    # =========================================================================
    # MODIFY BOOKING
    # =========================================================================
    MODIFY_SUCCESS = auto()
    MODIFY_ERROR_NO_AVAILABILITY = auto()
    MODIFY_ERROR_REQUIRES_HOST = auto()
    MODIFY_ERROR_PAST_BOOKING = auto()
    MODIFY_ERROR_API_EXCEPTION = auto()


def _build_availability_response(
    times_available: list[dict], party_size: int = 2, rid: int = 1
) -> dict[str, Any]:
    """Build OpenTable availability API response format with full realistic data."""
    times = [t["time"] for t in times_available]
    return {
        "rid": rid,
        "party_size": party_size,
        "times": times,
        "times_available": times_available,
        # Include additional realistic API fields
        "request_time": times[0] if times else None,
        "restaurant_name": "The Test Kitchen",
        "restaurant_timezone": "Europe/London",
    }


def _build_time_slot(
    time: str,
    availability_type: str = "Standard",
    table_types: list[str] | None = None,
    dining_area_id: int = 1,
    dining_area_name: str = "Main Dining Room",
    experience_id: int | None = None,
    experience_ids: list[int] | None = None,
    cancellation_policy: dict | None = None,
) -> dict[str, Any]:
    """Build a single time slot in OpenTable format with full details."""
    if table_types is None:
        table_types = ["default"]

    dining_area = {
        "id": dining_area_id,
        "name": dining_area_name,
        "table_type": table_types,
    }

    # Add experience_ids to dining area if provided
    if experience_ids:
        dining_area["experience_ids"] = experience_ids
    elif experience_id:
        dining_area["experience_ids"] = [experience_id]

    avail_type = {"type": availability_type, "diningArea": [dining_area]}

    if experience_id:
        avail_type["experienceId"] = experience_id

    if cancellation_policy:
        avail_type["cancellationPolicy"] = cancellation_policy
        avail_type["experienceCancellationPolicy"] = [
            {"experienceId": experience_id or "default", **cancellation_policy}
        ]

    return {"time": time, "availability_types": [avail_type]}


def _build_surrounding_slots(
    center_time: str,
    include_center: bool = True,
    offsets_minutes: list[int] | None = None,
    table_types_per_slot: dict[int, list[str]] | None = None,
) -> list[dict]:
    """
    Build realistic surrounding availability slots around a center time.

    Args:
        center_time: The center time in ISO format (e.g., "2026-01-07T19:00")
        include_center: Whether to include the center time in results
        offsets_minutes: List of minute offsets from center (default: [-30, -15, 0, +15, +30, +45, +60])
        table_types_per_slot: Dict mapping offset to table types (default: varied realistic types)

    Returns:
        List of time slots with realistic table type variety
    """
    center_dt = dt_module.fromisoformat(center_time)

    if offsets_minutes is None:
        offsets_minutes = [-30, -15, 0, 15, 30, 45, 60]

    # Default table type variety - different types available at different times
    if table_types_per_slot is None:
        table_types_per_slot = {
            -30: ["default", "outdoor"],
            -15: ["default", "bar", "highTop"],
            0: ["default", "outdoor", "highTop", "bar"],
            15: ["default", "outdoor"],
            30: ["default", "bar"],
            45: ["default", "highTop"],
            60: ["default", "outdoor", "bar"],
        }

    slots = []
    for offset in offsets_minutes:
        if offset == 0 and not include_center:
            continue

        slot_dt = center_dt + timedelta(minutes=offset)
        slot_time = slot_dt.strftime("%Y-%m-%dT%H:%M")

        table_types = table_types_per_slot.get(offset, ["default"])

        slots.append(
            _build_time_slot(
                time=slot_time,
                table_types=table_types,
                dining_area_id=1,
                dining_area_name="Main Dining Room",
            )
        )

    return slots


def _build_many_slots(
    center_time: str,
    num_slots: int = 20,
    include_experiences: bool = True,
    include_payment_policies: bool = True,
) -> list[dict]:
    """
    Build a large number of availability slots to test LLM handling of cluttered prompts.

    Creates slots across the entire day with varied table types, experiences,
    and payment policies to simulate a very busy restaurant with many options.
    """
    center_dt = dt_module.fromisoformat(center_time)

    # Generate slots across a 6-hour window centered on the requested time
    offsets = list(range(-180, 181, 15))  # Every 15 mins for 6 hours

    # Limit to requested number
    offsets = offsets[:num_slots]

    # Varied table types for realism
    all_table_types = ["default", "outdoor", "highTop", "bar", "counter"]

    # Experience IDs for variety
    experience_defs = [
        (12345, "Valentine's Special", "Romantic 4-course dinner"),
        (12346, "Sunday Roast", "Traditional roast with all the trimmings"),
        (12347, "Chef's Tasting Menu", "7-course seasonal menu"),
        (12348, "Wine Pairing Experience", "5 courses with matched wines"),
        (12349, "Afternoon Tea", "Traditional afternoon tea service"),
    ]

    slots = []
    for i, offset in enumerate(offsets):
        slot_dt = center_dt + timedelta(minutes=offset)
        slot_time = slot_dt.strftime("%Y-%m-%dT%H:%M")

        # Vary table types based on slot position
        if i % 3 == 0:
            table_types = ["default", "outdoor", "highTop"]
        elif i % 3 == 1:
            table_types = ["default", "bar"]
        else:
            table_types = all_table_types

        # Add standard slot
        slots.append(
            _build_time_slot(
                time=slot_time,
                table_types=table_types,
                dining_area_id=1,
                dining_area_name="Main Dining Room",
            )
        )

        # Add experience slots occasionally
        if include_experiences and i % 4 == 0:
            exp_id, exp_name, exp_desc = experience_defs[i % len(experience_defs)]

            cancellation_policy = None
            if include_payment_policies and i % 8 == 0:
                cancellation_policy = {"type": "Deposit", "id": f"dep-{exp_id}"}
            elif include_payment_policies and i % 12 == 0:
                cancellation_policy = {"type": "Prepayment", "id": f"prepay-{exp_id}"}

            slots.append(
                _build_time_slot(
                    time=slot_time,
                    availability_type="Experience",
                    table_types=["default"],
                    dining_area_id=2,
                    dining_area_name="Private Dining",
                    experience_id=exp_id,
                    experience_ids=[exp_id],
                    cancellation_policy=cancellation_policy,
                )
            )

        # Add second dining area occasionally
        if i % 5 == 0:
            slots.append(
                _build_time_slot(
                    time=slot_time,
                    table_types=["outdoor"],
                    dining_area_id=3,
                    dining_area_name="Garden Terrace",
                )
            )

    return slots


def _build_booking(
    reservation_id: str,
    date_time: str,
    party_size: int = 2,
    first_name: str = "Test",
    last_name: str = "User",
    status: str = "Modifiable",
    special_request: str | None = None,
    experience_id: int | None = None,
) -> dict[str, Any]:
    """Build a booking in OpenTable format."""
    # Generate a stable confirmation number from reservation_id
    conf_num = abs(hash(reservation_id)) % 100000
    booking = {
        "reservation_id": reservation_id,
        "restaurant_id": 1,
        "date_time": date_time,
        "party_size": party_size,
        "first_name": first_name,
        "last_name": last_name,
        "status": status,
        "confirmation_number": conf_num,
    }
    if special_request:
        booking["special_request"] = special_request
    if experience_id:
        booking["experience_id"] = experience_id
    return booking


def _future_datetime(days: int = 1, hour: int = 19, minute: int = 0) -> str:
    """Generate a future datetime string."""
    dt = datetime.fromisoformat(MOCK_CURRENT_TIME) + timedelta(days=days)
    return dt.replace(hour=hour, minute=minute, second=0, microsecond=0).strftime(
        "%Y-%m-%dT%H:%M"
    )


def get_fixture_data(
    fixture: ApiFixture, reference_now: datetime | None = None
) -> ApiResponseFixture:
    """Get the full fixture data for an API fixture."""
    fixture_now = (
        reference_now
        if isinstance(reference_now, datetime)
        else datetime.fromisoformat(MOCK_CURRENT_TIME)
    )

    def _future_datetime(days=1, hour=19, minute=0):
        return (
            (fixture_now + timedelta(days=days))
            .replace(hour=hour, minute=minute, second=0, microsecond=0)
            .strftime("%Y-%m-%dT%H:%M")
        )

    # Future time for dynamic dates
    tomorrow_7pm = _future_datetime(days=1, hour=19)
    tomorrow_645pm = _future_datetime(days=1, hour=18, minute=45)
    tomorrow_715pm = _future_datetime(days=1, hour=19, minute=15)
    tomorrow_8pm = _future_datetime(days=1, hour=20)
    tomorrow_5pm = _future_datetime(days=1, hour=17)
    tomorrow_9pm = _future_datetime(days=1, hour=21)

    fixtures = {
        # =====================================================================
        # AVAILABILITY - Exact match (with realistic surrounding availability)
        # =====================================================================
        ApiFixture.AVAIL_EXACT_SLOT: ApiResponseFixture(
            name="Exact slot available",
            description="Requested time is available with default table type, plus surrounding times",
            http_response=_build_availability_response(
                [
                    # Exact requested time with multiple table options
                    _build_time_slot(
                        tomorrow_7pm, table_types=["default", "outdoor", "bar"]
                    ),
                    # Also show availability at nearby times (realistic API behavior)
                    _build_time_slot(
                        tomorrow_645pm, table_types=["default", "outdoor"]
                    ),
                    _build_time_slot(
                        tomorrow_715pm, table_types=["default", "highTop"]
                    ),
                    _build_time_slot(
                        tomorrow_8pm, table_types=["default", "outdoor", "bar"]
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_EXACT_OUTDOOR: ApiResponseFixture(
            name="Outdoor seating available",
            description="Outdoor/patio seating available at requested time, plus other options",
            http_response=_build_availability_response(
                [
                    # Exact match with outdoor
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["outdoor"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    # Other table types also at this time
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["default", "bar"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    # Garden terrace has outdoor too
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                    # Nearby times
                    _build_time_slot(
                        tomorrow_645pm, table_types=["outdoor", "default"]
                    ),
                    _build_time_slot(
                        tomorrow_715pm, table_types=["default", "highTop"]
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_EXACT_BAR: ApiResponseFixture(
            name="Bar seating available",
            description="Bar seating available at requested time, plus other options",
            http_response=_build_availability_response(
                [
                    # Exact match with bar seating
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["bar"],
                        dining_area_id=4,
                        dining_area_name="Cocktail Bar",
                    ),
                    # Other options at same time
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["default", "highTop"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    # Nearby times
                    _build_time_slot(tomorrow_645pm, table_types=["bar", "highTop"]),
                    _build_time_slot(tomorrow_715pm, table_types=["default", "bar"]),
                    _build_time_slot(tomorrow_8pm, table_types=["bar"]),
                ]
            ),
        ),
        ApiFixture.AVAIL_EXACT_HIGH_TOP: ApiResponseFixture(
            name="High top available",
            description="High top table available at requested time, plus other options",
            http_response=_build_availability_response(
                [
                    # Exact match with high top
                    _build_time_slot(tomorrow_7pm, table_types=["highTop"]),
                    # Other options at same time
                    _build_time_slot(
                        tomorrow_7pm, table_types=["default", "outdoor", "bar"]
                    ),
                    # Nearby times with high tops
                    _build_time_slot(
                        tomorrow_645pm, table_types=["default", "highTop"]
                    ),
                    _build_time_slot(tomorrow_715pm, table_types=["highTop", "bar"]),
                ]
            ),
        ),
        ApiFixture.AVAIL_EXACT_COUNTER: ApiResponseFixture(
            name="Counter seating available",
            description="Counter seating available at requested time, plus other options",
            http_response=_build_availability_response(
                [
                    # Exact match with counter
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["counter"],
                        dining_area_id=5,
                        dining_area_name="Chef's Counter",
                    ),
                    # Other options at same time
                    _build_time_slot(tomorrow_7pm, table_types=["default", "bar"]),
                    # Nearby times
                    _build_time_slot(
                        tomorrow_645pm, table_types=["default", "counter"]
                    ),
                    _build_time_slot(tomorrow_8pm, table_types=["counter"]),
                ]
            ),
        ),
        ApiFixture.AVAIL_EXACT_MULTIPLE_TYPES: ApiResponseFixture(
            name="Multiple table types available",
            description="Several table types available - user chooses, with surrounding times",
            http_response=_build_availability_response(
                [
                    # Exact match with many types
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["default", "outdoor", "highTop", "bar", "counter"],
                    ),
                    # Different dining areas at same time
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["bar", "highTop"],
                        dining_area_id=4,
                        dining_area_name="Cocktail Bar",
                    ),
                    # Nearby times
                    _build_time_slot(
                        tomorrow_645pm, table_types=["default", "outdoor", "bar"]
                    ),
                    _build_time_slot(
                        tomorrow_715pm, table_types=["default", "highTop"]
                    ),
                    _build_time_slot(
                        tomorrow_8pm,
                        table_types=["default", "outdoor", "highTop", "bar"],
                    ),
                ]
            ),
        ),
        # =====================================================================
        # AVAILABILITY - With deposit/payment (realistic with alternatives)
        # =====================================================================
        ApiFixture.AVAIL_DEPOSIT_REQUIRED: ApiResponseFixture(
            name="Deposit required",
            description="Slot available but requires deposit, plus nearby times",
            http_response=_build_availability_response(
                [
                    # Exact time requires deposit
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["default", "outdoor"],
                        cancellation_policy={"type": "Deposit", "id": "deposit-001"},
                    ),
                    # Nearby times also require deposit (realistic for busy nights)
                    _build_time_slot(
                        tomorrow_645pm,
                        table_types=["default"],
                        cancellation_policy={"type": "Deposit", "id": "deposit-001"},
                    ),
                    _build_time_slot(
                        tomorrow_715pm,
                        table_types=["default", "bar"],
                        cancellation_policy={"type": "Deposit", "id": "deposit-001"},
                    ),
                    _build_time_slot(
                        tomorrow_8pm,
                        table_types=["default", "outdoor"],
                        cancellation_policy={"type": "Deposit", "id": "deposit-001"},
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_CARD_HOLD_REQUIRED: ApiResponseFixture(
            name="Card hold required",
            description="Slot available but requires card hold, plus nearby times",
            http_response=_build_availability_response(
                [
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["default", "highTop"],
                        cancellation_policy={"type": "Hold", "id": "hold-001"},
                    ),
                    _build_time_slot(
                        tomorrow_645pm,
                        table_types=["default"],
                        cancellation_policy={"type": "Hold", "id": "hold-001"},
                    ),
                    _build_time_slot(
                        tomorrow_715pm,
                        table_types=["default", "outdoor"],
                        cancellation_policy={"type": "Hold", "id": "hold-001"},
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_PREPAYMENT_REQUIRED: ApiResponseFixture(
            name="Prepayment required",
            description="Experience requires prepayment, plus standard booking options",
            http_response=_build_availability_response(
                [
                    # Experience slot requiring prepayment
                    _build_time_slot(
                        tomorrow_7pm,
                        availability_type="Experience",
                        experience_id=12345,
                        experience_ids=[12345],
                        cancellation_policy={"type": "Prepayment", "id": "prepay-001"},
                    ),
                    # Standard booking also available (no prepayment)
                    _build_time_slot(tomorrow_7pm, table_types=["default", "outdoor"]),
                    # Nearby times
                    _build_time_slot(tomorrow_645pm, table_types=["default"]),
                    _build_time_slot(tomorrow_715pm, table_types=["default", "bar"]),
                ]
            ),
        ),
        # =====================================================================
        # AVAILABILITY - Alternatives (realistic with varied table types)
        # =====================================================================
        ApiFixture.AVAIL_CLOSE_ALTERNATIVES: ApiResponseFixture(
            name="Close alternatives",
            description="Exact time not available, but 6:45pm, 7:15pm, 8pm are with varied table types",
            http_response=_build_availability_response(
                [
                    # 6:45pm has outdoor and default
                    _build_time_slot(
                        tomorrow_645pm,
                        table_types=["default", "outdoor"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    _build_time_slot(
                        tomorrow_645pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                    # 7:15pm has multiple options
                    _build_time_slot(
                        tomorrow_715pm,
                        table_types=["default", "highTop"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    _build_time_slot(
                        tomorrow_715pm,
                        table_types=["bar"],
                        dining_area_id=4,
                        dining_area_name="Cocktail Bar",
                    ),
                    # 8pm has good availability
                    _build_time_slot(
                        tomorrow_8pm,
                        table_types=["default", "outdoor", "bar"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    _build_time_slot(
                        tomorrow_8pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_SAME_DAY_ONLY: ApiResponseFixture(
            name="Same day only",
            description="Only 5pm and 9pm available on requested day with varied table types",
            http_response=_build_availability_response(
                [
                    # 5pm has limited options
                    _build_time_slot(tomorrow_5pm, table_types=["default"]),
                    _build_time_slot(
                        tomorrow_5pm,
                        table_types=["bar"],
                        dining_area_id=4,
                        dining_area_name="Cocktail Bar",
                    ),
                    # 9pm has more options
                    _build_time_slot(
                        tomorrow_9pm, table_types=["default", "outdoor", "highTop"]
                    ),
                    _build_time_slot(
                        tomorrow_9pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_FULLY_BOOKED: ApiResponseFixture(
            name="Fully booked",
            description="No availability at all",
            http_response={
                "rid": 1,
                "party_size": 2,
                "times": [],
                "times_available": [],
                "restaurant_name": "The Test Kitchen",
                "restaurant_timezone": "Europe/London",
            },
        ),
        # =====================================================================
        # AVAILABILITY - Realistic (full responses with surrounding availability)
        # =====================================================================
        ApiFixture.AVAIL_REALISTIC_EXACT_WITH_SURROUNDING: ApiResponseFixture(
            name="Exact match with surrounding availability",
            description="Realistic response: exact time available plus many other times around it with varied table types",
            http_response=_build_availability_response(
                _build_surrounding_slots(tomorrow_7pm, include_center=True)
            ),
        ),
        ApiFixture.AVAIL_REALISTIC_MANY_TABLE_TYPES: ApiResponseFixture(
            name="Many table types across multiple dining areas",
            description="Realistic response: matching table type plus alternatives in different areas",
            http_response=_build_availability_response(
                [
                    # Main request match - outdoor at 7pm
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["outdoor"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    # Also available at 7pm - other table types in main area
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["default", "highTop", "bar"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    # Garden terrace has outdoor too
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                    # Bar area
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["bar", "highTop"],
                        dining_area_id=4,
                        dining_area_name="Cocktail Bar",
                    ),
                    # Adjacent times with various types
                    _build_time_slot(
                        tomorrow_645pm,
                        table_types=["outdoor", "default"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    _build_time_slot(
                        tomorrow_645pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                    _build_time_slot(
                        tomorrow_715pm,
                        table_types=["default", "outdoor", "bar"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    _build_time_slot(
                        tomorrow_8pm,
                        table_types=["default", "highTop"],
                        dining_area_id=1,
                        dining_area_name="Main Dining Room",
                    ),
                    _build_time_slot(
                        tomorrow_8pm,
                        table_types=["outdoor"],
                        dining_area_id=3,
                        dining_area_name="Garden Terrace",
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_REALISTIC_OVERLOADED: ApiResponseFixture(
            name="Overloaded availability (LLM clutter test)",
            description="Very busy restaurant with tons of availability - tests LLM ability to parse cluttered data",
            http_response=_build_availability_response(
                _build_many_slots(
                    tomorrow_7pm,
                    num_slots=25,
                    include_experiences=True,
                    include_payment_policies=True,
                )
            ),
        ),
        # =====================================================================
        # AVAILABILITY - Experiences (realistic with surrounding times & table types)
        # =====================================================================
        ApiFixture.AVAIL_EXPERIENCE_SINGLE: ApiResponseFixture(
            name="Single experience available",
            description="One experience offered alongside standard booking, with varied times",
            http_response=_build_availability_response(
                [
                    # Standard booking at requested time
                    _build_time_slot(
                        tomorrow_7pm, table_types=["default", "outdoor", "bar"]
                    ),
                    # Experience also at requested time
                    _build_time_slot(
                        tomorrow_7pm,
                        availability_type="Experience",
                        experience_id=12345,
                        experience_ids=[12345],
                        dining_area_id=2,
                        dining_area_name="Private Dining",
                    ),
                    # Nearby standard times
                    _build_time_slot(
                        tomorrow_645pm, table_types=["default", "outdoor"]
                    ),
                    _build_time_slot(
                        tomorrow_715pm, table_types=["default", "highTop"]
                    ),
                    _build_time_slot(
                        tomorrow_8pm, table_types=["default", "outdoor", "bar"]
                    ),
                    # Experience also at nearby time
                    _build_time_slot(
                        tomorrow_8pm,
                        availability_type="Experience",
                        experience_id=12345,
                        experience_ids=[12345],
                        dining_area_id=2,
                        dining_area_name="Private Dining",
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_EXPERIENCE_MULTIPLE: ApiResponseFixture(
            name="Multiple experiences available",
            description="Several experiences offered across times with various table types",
            http_response=_build_availability_response(
                [
                    # Standard booking options
                    _build_time_slot(
                        tomorrow_7pm, table_types=["default", "outdoor", "highTop"]
                    ),
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["bar"],
                        dining_area_id=4,
                        dining_area_name="Cocktail Bar",
                    ),
                    # Multiple experiences at requested time
                    _build_time_slot(
                        tomorrow_7pm,
                        availability_type="Experience",
                        experience_id=12345,
                        experience_ids=[12345],
                        dining_area_id=2,
                        dining_area_name="Private Dining",
                    ),
                    _build_time_slot(
                        tomorrow_7pm,
                        availability_type="Experience",
                        experience_id=12346,
                        experience_ids=[12346],
                        dining_area_id=2,
                        dining_area_name="Private Dining",
                    ),
                    # Nearby standard times
                    _build_time_slot(tomorrow_645pm, table_types=["default"]),
                    _build_time_slot(
                        tomorrow_715pm, table_types=["default", "outdoor"]
                    ),
                    _build_time_slot(tomorrow_8pm, table_types=["default", "bar"]),
                    # Experience at other times too
                    _build_time_slot(
                        tomorrow_8pm,
                        availability_type="Experience",
                        experience_id=12345,
                        experience_ids=[12345],
                    ),
                ]
            ),
        ),
        ApiFixture.AVAIL_EXPERIENCE_WITH_PRICES: ApiResponseFixture(
            name="Experience with price options",
            description="Experience with multiple price tiers plus standard booking options",
            http_response=_build_availability_response(
                [
                    # Experience requiring prepayment
                    _build_time_slot(
                        tomorrow_7pm,
                        availability_type="Experience",
                        experience_id=12347,
                        experience_ids=[12347],
                        dining_area_id=2,
                        dining_area_name="Private Dining",
                        cancellation_policy={"type": "Prepayment", "id": "prepay-002"},
                    ),
                    # Standard booking also available
                    _build_time_slot(tomorrow_7pm, table_types=["default", "outdoor"]),
                    _build_time_slot(
                        tomorrow_7pm,
                        table_types=["bar"],
                        dining_area_id=4,
                        dining_area_name="Cocktail Bar",
                    ),
                    # Nearby times
                    _build_time_slot(
                        tomorrow_645pm, table_types=["default", "highTop"]
                    ),
                    _build_time_slot(tomorrow_715pm, table_types=["default"]),
                ]
            ),
        ),
        # =====================================================================
        # AVAILABILITY - Errors
        # =====================================================================
        ApiFixture.AVAIL_ERROR_CLOSED: ApiResponseFixture(
            name="Restaurant closed",
            description="Restaurant is closed on requested date",
            http_response={"errors": [{"code": "RESTAURANT_CLOSED"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="RestaurantClosed",
        ),
        ApiFixture.AVAIL_ERROR_PARTY_TOO_LARGE: ApiResponseFixture(
            name="Party too large",
            description="Party size exceeds maximum",
            http_response={"errors": [{"code": "OVER_MAX_GROUP_SIZE"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="OverMaxGroupSize",
        ),
        ApiFixture.AVAIL_ERROR_DATE_IN_PAST: ApiResponseFixture(
            name="Date in past",
            description="Requested date has already passed",
            http_response={"errors": [{"code": "DATE_TIME_IN_PAST"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="DateTimeInPast",
        ),
        ApiFixture.AVAIL_ERROR_TOO_SOON: ApiResponseFixture(
            name="Too short notice",
            description="Booking too close to requested time",
            http_response={"errors": [{"code": "INVALID_START_DATE_TIME"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="InvalidStartDatetime",
        ),
        ApiFixture.AVAIL_ERROR_API_EXCEPTION: ApiResponseFixture(
            name="API exception",
            description="API returned unexpected error",
            http_response={"errors": [{"message": "Internal server error"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="APIException",
        ),
        ApiFixture.AVAIL_ERROR_INVALID_TOKEN: ApiResponseFixture(
            name="Invalid token",
            description="Authentication token expired or invalid",
            http_response={"errors": [{"code": "INVALID_TOKEN"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="InvalidToken",
        ),
        # =====================================================================
        # LOOKUP BOOKINGS
        # =====================================================================
        ApiFixture.LOOKUP_NONE: ApiResponseFixture(
            name="No bookings found",
            description="Customer has no bookings",
            http_response={"reservations": []},
        ),
        ApiFixture.LOOKUP_SINGLE: ApiResponseFixture(
            name="Single booking",
            description="Customer has one upcoming booking",
            http_response={
                "reservations": [
                    {
                        "reservation_id": CANONICAL_LOOKUP_RESERVATION_ID,
                        "restaurant_id": 1,
                        "date_time": _future_datetime(1),
                        "party_size": CANONICAL_PARTY_SIZE,
                        "first_name": CANONICAL_FIRST_NAME,
                        "last_name": CANONICAL_LAST_NAME,
                        "status": "Modifiable",
                        "confirmation_number": CANONICAL_LOOKUP_CONFIRMATION_NUMBER,
                        "special_request": "Date night",
                    }
                ]
            },
        ),
        ApiFixture.LOOKUP_SINGLE_EXPERIENCE: ApiResponseFixture(
            name="Single experience booking",
            description="Customer has one booking with experience",
            http_response={
                "reservations": [
                    _build_booking(
                        "res-002",
                        _future_datetime(2),
                        party_size=4,
                        first_name="Jane",
                        last_name="Doe",
                        experience_id=12345,
                    )
                ]
            },
        ),
        ApiFixture.LOOKUP_TWO: ApiResponseFixture(
            name="Two bookings",
            description="Customer has two bookings - disambiguation needed",
            http_response={
                "reservations": [
                    _build_booking(
                        "res-003a",
                        _future_datetime(1),
                        first_name="Mike",
                        last_name="Johnson",
                    ),
                    _build_booking(
                        "res-003b",
                        _future_datetime(3),
                        party_size=4,
                        first_name="Mike",
                        last_name="Johnson",
                    ),
                ]
            },
        ),
        ApiFixture.LOOKUP_MULTIPLE: ApiResponseFixture(
            name="Multiple bookings",
            description="Customer has many bookings",
            http_response={
                "reservations": [
                    _build_booking(
                        "res-004a",
                        _future_datetime(1, hour=12),
                        first_name="Sarah",
                        last_name="Williams",
                    ),
                    _build_booking(
                        "res-004b",
                        _future_datetime(1, hour=19),
                        party_size=4,
                        first_name="Sarah",
                        last_name="Williams",
                    ),
                    _build_booking(
                        "res-004c",
                        _future_datetime(3),
                        party_size=6,
                        first_name="Sarah",
                        last_name="Williams",
                    ),
                    _build_booking(
                        "res-004d",
                        _future_datetime(7),
                        experience_id=12345,
                        first_name="Sarah",
                        last_name="Williams",
                    ),
                ]
            },
        ),
        ApiFixture.LOOKUP_ERROR_INVALID_PHONE: ApiResponseFixture(
            name="Invalid phone number",
            description="Phone number format invalid",
            http_response={"errors": [{"code": "ILLEGAL_PHONE_NUMBER"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="IllegalPhoneNumber",
        ),
        ApiFixture.LOOKUP_ERROR_API_EXCEPTION: ApiResponseFixture(
            name="Lookup API exception",
            description="API error during lookup",
            http_response={"errors": [{"message": "Service unavailable"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="APIException",
        ),
        # =====================================================================
        # LOCK SLOT
        # =====================================================================
        ApiFixture.LOCK_SUCCESS: ApiResponseFixture(
            name="Lock successful",
            description="Slot locked successfully",
            http_response={
                "reservation_token": CANONICAL_TOKEN,
                "expires_at": _future_datetime(0, hour=23, minute=59),
            },
        ),
        ApiFixture.LOCK_ERROR_NO_AVAILABILITY: ApiResponseFixture(
            name="Lock failed - no availability",
            description="Slot was taken before lock completed",
            http_response={
                "errors": [
                    {
                        "code": "NoAvailability",
                        "message": "No availability found for the given parameters",
                    }
                ]
            },
            http_status_ok=False,
            http_status_code=404,
            expected_success=False,
            expected_error_code="NoAvailability",
        ),
        ApiFixture.LOCK_ERROR_API_EXCEPTION: ApiResponseFixture(
            name="Lock API exception",
            description="API error during lock",
            http_response={"errors": [{"message": "Timeout"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="APIException",
        ),
        # =====================================================================
        # MAKE BOOKING (FINALIZE)
        # =====================================================================
        ApiFixture.BOOK_SUCCESS: ApiResponseFixture(
            name="Booking successful",
            description="Booking confirmed",
            http_response={
                "reservation_id": CANONICAL_RESERVATION_ID,
                "confirmation_number": CANONICAL_CONFIRMATION_NUMBER,
                "date_time": _future_datetime(1),
                "party_size": CANONICAL_PARTY_SIZE,
                "status": "Confirmed",
            },
        ),
        ApiFixture.BOOK_SUCCESS_WITH_NOTES: ApiResponseFixture(
            name="Booking with notes",
            description="Booking confirmed with special requests",
            http_response={
                "reservation_id": CANONICAL_RESERVATION_ID,
                "confirmation_number": CANONICAL_CONFIRMATION_NUMBER,
                "date_time": _future_datetime(1),
                "party_size": CANONICAL_PARTY_SIZE,
                "status": "Confirmed",
                "special_request": "Allergies: nuts. Window seat preferred.",
            },
        ),
        ApiFixture.BOOK_SUCCESS_EXPERIENCE: ApiResponseFixture(
            name="Experience booking",
            description="Experience booking confirmed",
            http_response={
                "reservation_id": CANONICAL_RESERVATION_ID,
                "confirmation_number": CANONICAL_CONFIRMATION_NUMBER,
                "date_time": _future_datetime(1),
                "party_size": CANONICAL_PARTY_SIZE,
                "status": "Confirmed",
                "experience_id": 12345,
            },
        ),
        ApiFixture.BOOK_ERROR_INVALID_PHONE: ApiResponseFixture(
            name="Booking failed - invalid phone",
            description="Phone number format rejected",
            http_response={"errors": [{"code": "ILLEGAL_PHONE_NUMBER"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="IllegalPhoneNumber",
        ),
        ApiFixture.BOOK_ERROR_NO_AVAILABILITY: ApiResponseFixture(
            name="Booking failed - slot taken",
            description="Slot was taken during finalization",
            http_response={"errors": [{"code": "NO_AVAILABILITY"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="NoAvailability",
        ),
        ApiFixture.BOOK_ERROR_MISSING_NAME: ApiResponseFixture(
            name="Booking failed - missing name",
            description="Customer name not provided",
            http_response={"errors": [{"code": "MISSING_FIRST_NAME"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="MissingFirstName",
        ),
        ApiFixture.BOOK_ERROR_API_EXCEPTION: ApiResponseFixture(
            name="Booking API exception",
            description="API error during booking",
            http_response={"errors": [{"message": "Database error"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="APIException",
        ),
        # =====================================================================
        # CANCEL BOOKING
        # =====================================================================
        ApiFixture.CANCEL_SUCCESS: ApiResponseFixture(
            name="Cancel successful",
            description="Booking cancelled successfully",
            http_response={"value": 123},
        ),
        ApiFixture.CANCEL_ERROR_REQUIRES_HOST: ApiResponseFixture(
            name="Cancel requires host",
            description="Large party or special booking needs host",
            http_response={"errors": [{"code": "REDIRECT_TO_HOST"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="RedirectToHost",
        ),
        ApiFixture.CANCEL_ERROR_NOT_FOUND: ApiResponseFixture(
            name="Cancel failed - not found",
            description="Booking not found or already cancelled",
            http_response={"errors": [{"code": "INVALID_RID_OR_RES_ID"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="InvalidRidOrResId",
        ),
        ApiFixture.CANCEL_ERROR_API_EXCEPTION: ApiResponseFixture(
            name="Cancel API exception",
            description="API error during cancellation",
            http_response={"errors": [{"message": "Service error"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="APIException",
        ),
        # =====================================================================
        # MODIFY BOOKING
        # =====================================================================
        ApiFixture.MODIFY_SUCCESS: ApiResponseFixture(
            name="Modify successful",
            description="Booking modified successfully",
            http_response={
                "reservation_id": "res-modify-001",
                "confirmation_number": 12348,
                "status": "Modified",
            },
        ),
        ApiFixture.MODIFY_ERROR_NO_AVAILABILITY: ApiResponseFixture(
            name="Modify failed - no availability",
            description="New time not available",
            http_response={"errors": [{"code": "NO_AVAILABILITY"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="NoAvailability",
        ),
        ApiFixture.MODIFY_ERROR_REQUIRES_HOST: ApiResponseFixture(
            name="Modify requires host",
            description="Modification requires host assistance",
            http_response={"errors": [{"code": "REDIRECT_TO_HOST"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="RedirectToHost",
        ),
        ApiFixture.MODIFY_ERROR_PAST_BOOKING: ApiResponseFixture(
            name="Modify failed - past booking",
            description="Cannot modify a past booking",
            http_response={"errors": [{"code": "CANNOT_MODIFY_RESERVATION_IN_PAST"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="CannotModifyReservationInPast",
        ),
        ApiFixture.MODIFY_ERROR_API_EXCEPTION: ApiResponseFixture(
            name="Modify API exception",
            description="API error during modification",
            http_response={"errors": [{"message": "Conflict"}]},
            http_status_ok=False,
            expected_success=False,
            expected_error_code="APIException",
        ),
    }

    return fixtures[fixture]


# =============================================================================
# TIER 2: CONVERSATION FLOWS
# =============================================================================


@dataclass
class FlowStep:
    """A single step in a conversation flow."""

    api_fixture: ApiFixture
    description: str
    expected_agent_action: str


@dataclass
class ConversationFlow:
    """
    A full conversation flow composed of API fixture steps.

    Each flow describes what happens during a complete call,
    including which API responses occur and what the agent should do.
    """

    id: int
    name: str
    description: str
    category: str
    steps: list[FlowStep] = field(default_factory=list)


# Flow definitions
CONVERSATION_FLOWS: dict[int, ConversationFlow] = {
    # =========================================================================
    # MAKE BOOKING - HAPPY PATHS (100-199)
    # =========================================================================
    101: ConversationFlow(
        id=101,
        name="Make → slot available",
        description="Exact time available, user provides details, booking confirmed",
        category="make_happy",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_EXACT_SLOT,
                "Check availability",
                "Confirm slot available",
            ),
            FlowStep(
                ApiFixture.LOCK_SUCCESS, "Lock the slot", "Collect customer details"
            ),
            FlowStep(
                ApiFixture.BOOK_SUCCESS,
                "Finalize booking",
                "Confirm with reference number",
            ),
        ],
    ),
    102: ConversationFlow(
        id=102,
        name="Make → outdoor seating",
        description="User requests outdoor, it's available",
        category="make_happy",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_EXACT_OUTDOOR,
                "Check outdoor availability",
                "Confirm patio available",
            ),
            FlowStep(
                ApiFixture.LOCK_SUCCESS, "Lock the slot", "Collect customer details"
            ),
            FlowStep(ApiFixture.BOOK_SUCCESS, "Finalize booking", "Confirm booking"),
        ],
    ),
    110: ConversationFlow(
        id=110,
        name="Make → with notes",
        description="User adds special requests/allergies",
        category="make_happy",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_EXACT_SLOT, "Check availability", "Confirm available"
            ),
            FlowStep(
                ApiFixture.LOCK_SUCCESS, "Lock the slot", "Collect details + notes"
            ),
            FlowStep(
                ApiFixture.BOOK_SUCCESS_WITH_NOTES,
                "Finalize with notes",
                "Confirm including notes",
            ),
        ],
    ),
    111: ConversationFlow(
        id=111,
        name="Make → phone retry success",
        description="First phone invalid, user provides new one",
        category="make_happy",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_EXACT_SLOT, "Check availability", "Confirm available"
            ),
            FlowStep(ApiFixture.LOCK_SUCCESS, "Lock the slot", "Collect details"),
            FlowStep(
                ApiFixture.BOOK_ERROR_INVALID_PHONE,
                "First attempt fails",
                "Ask for different number",
            ),
            FlowStep(ApiFixture.BOOK_SUCCESS, "Retry succeeds", "Confirm booking"),
        ],
    ),
    # =========================================================================
    # MAKE BOOKING - ALTERNATIVES (200-299)
    # =========================================================================
    201: ConversationFlow(
        id=201,
        name="Alt close → user accepts",
        description="7pm unavailable, offered 6:45/7:15, user accepts alternative",
        category="make_alt",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_CLOSE_ALTERNATIVES,
                "Check 7pm",
                "Offer 6:45, 7:15, 8pm",
            ),
            FlowStep(
                ApiFixture.LOCK_SUCCESS, "User picks 7:15, lock it", "Collect details"
            ),
            FlowStep(ApiFixture.BOOK_SUCCESS, "Finalize", "Confirm booking"),
        ],
    ),
    202: ConversationFlow(
        id=202,
        name="Alt close → user declines",
        description="User rejects all alternatives, call ends",
        category="make_alt",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_CLOSE_ALTERNATIVES, "Check 7pm", "Offer alternatives"
            ),
            # No more API calls - user declines, call ends
        ],
    ),
    211: ConversationFlow(
        id=211,
        name="Alt same day → user accepts",
        description="Only 5pm and 9pm available, user takes 9pm",
        category="make_alt",
        steps=[
            FlowStep(ApiFixture.AVAIL_SAME_DAY_ONLY, "Check 7pm", "Offer 5pm or 9pm"),
            FlowStep(ApiFixture.LOCK_SUCCESS, "User picks 9pm", "Collect details"),
            FlowStep(ApiFixture.BOOK_SUCCESS, "Finalize", "Confirm booking"),
        ],
    ),
    221: ConversationFlow(
        id=221,
        name="Fully booked → tries new day",
        description="Day fully booked, user requests different day",
        category="make_alt",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_FULLY_BOOKED, "Check Saturday", "Inform fully booked"
            ),
            FlowStep(
                ApiFixture.AVAIL_EXACT_SLOT, "User asks Sunday", "Sunday available"
            ),
            FlowStep(ApiFixture.LOCK_SUCCESS, "Lock Sunday slot", "Collect details"),
            FlowStep(ApiFixture.BOOK_SUCCESS, "Finalize", "Confirm booking"),
        ],
    ),
    # =========================================================================
    # MAKE BOOKING - PAYMENT (300-399)
    # =========================================================================
    301: ConversationFlow(
        id=301,
        name="Deposit → user accepts",
        description="Booking requires deposit, user agrees",
        category="make_payment",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_DEPOSIT_REQUIRED,
                "Check availability",
                "Inform deposit required",
            ),
            FlowStep(ApiFixture.LOCK_SUCCESS, "User accepts, lock", "Collect details"),
            FlowStep(
                ApiFixture.BOOK_SUCCESS, "Finalize", "Confirm + deposit instructions"
            ),
        ],
    ),
    302: ConversationFlow(
        id=302,
        name="Deposit → user declines",
        description="User doesn't want to pay deposit",
        category="make_payment",
        steps=[
            FlowStep(
                ApiFixture.AVAIL_DEPOSIT_REQUIRED,
                "Check availability",
                "Inform deposit required",
            ),
            # User declines - call ends
        ],
    ),
    # =========================================================================
    # LOOKUP BOOKING (600-699)
    # =========================================================================
    601: ConversationFlow(
        id=601,
        name="Lookup none → alt number",
        description="No bookings found, user provides different number",
        category="lookup",
        steps=[
            FlowStep(ApiFixture.LOOKUP_NONE, "Search by phone", "No bookings found"),
            FlowStep(
                ApiFixture.LOOKUP_SINGLE, "User gives alt number", "Found booking"
            ),
        ],
    ),
    611: ConversationFlow(
        id=611,
        name="Lookup single → confirms",
        description="One booking found, user confirms details",
        category="lookup",
        steps=[
            FlowStep(
                ApiFixture.LOOKUP_SINGLE, "Search by phone", "Read back booking details"
            ),
        ],
    ),
    612: ConversationFlow(
        id=612,
        name="Lookup single → cancels",
        description="One booking found, user cancels it",
        category="lookup",
        steps=[
            FlowStep(ApiFixture.LOOKUP_SINGLE, "Search by phone", "Read back booking"),
            FlowStep(
                ApiFixture.CANCEL_SUCCESS,
                "User confirms cancel",
                "Confirm cancellation",
            ),
        ],
    ),
    621: ConversationFlow(
        id=621,
        name="Lookup two → selects first",
        description="Two bookings, user picks first one",
        category="lookup",
        steps=[
            FlowStep(ApiFixture.LOOKUP_TWO, "Search by phone", "Ask which booking"),
            # User selects - further action depends on intent
        ],
    ),
    # =========================================================================
    # CANCEL BOOKING (700-799)
    # =========================================================================
    701: ConversationFlow(
        id=701,
        name="Cancel → success",
        description="User cancels booking successfully",
        category="cancel",
        steps=[
            FlowStep(
                ApiFixture.LOOKUP_SINGLE, "Find booking", "Confirm cancellation intent"
            ),
            FlowStep(ApiFixture.CANCEL_SUCCESS, "Process cancel", "Confirm cancelled"),
        ],
    ),
    702: ConversationFlow(
        id=702,
        name="Cancel → changed mind",
        description="User decides to keep booking",
        category="cancel",
        steps=[
            FlowStep(
                ApiFixture.LOOKUP_SINGLE, "Find booking", "Confirm cancellation intent"
            ),
            # User changes mind - no cancel API call
        ],
    ),
    703: ConversationFlow(
        id=703,
        name="Cancel → needs host",
        description="Large party cancel requires host transfer",
        category="cancel",
        steps=[
            FlowStep(ApiFixture.LOOKUP_SINGLE, "Find booking", "Confirm cancellation"),
            FlowStep(
                ApiFixture.CANCEL_ERROR_REQUIRES_HOST,
                "Try to cancel",
                "Transfer to host",
            ),
        ],
    ),
    # =========================================================================
    # MODIFY BOOKING (800-899)
    # =========================================================================
    801: ConversationFlow(
        id=801,
        name="Modify time → success",
        description="User changes booking time",
        category="modify",
        steps=[
            FlowStep(ApiFixture.LOOKUP_SINGLE, "Find booking", "Confirm modification"),
            FlowStep(
                ApiFixture.AVAIL_EXACT_SLOT, "Check new time", "New time available"
            ),
            FlowStep(ApiFixture.MODIFY_SUCCESS, "Process change", "Confirm modified"),
        ],
    ),
    811: ConversationFlow(
        id=811,
        name="Modify unavail → accepts alt",
        description="New time not available, user accepts alternative",
        category="modify",
        steps=[
            FlowStep(ApiFixture.LOOKUP_SINGLE, "Find booking", "User wants new time"),
            FlowStep(
                ApiFixture.AVAIL_CLOSE_ALTERNATIVES,
                "Check new time",
                "Offer alternatives",
            ),
            FlowStep(ApiFixture.MODIFY_SUCCESS, "User picks alt", "Confirm modified"),
        ],
    ),
    812: ConversationFlow(
        id=812,
        name="Modify unavail → keeps original",
        description="New time not available, user keeps original",
        category="modify",
        steps=[
            FlowStep(ApiFixture.LOOKUP_SINGLE, "Find booking", "User wants new time"),
            FlowStep(ApiFixture.AVAIL_FULLY_BOOKED, "Check new time", "Not available"),
            # User decides to keep original
        ],
    ),
}


def get_flow_by_id(flow_id: int) -> ConversationFlow | None:
    """Get a conversation flow by ID."""
    return CONVERSATION_FLOWS.get(flow_id)


def get_flows_by_category(category: str) -> list[ConversationFlow]:
    """Get all flows in a category."""
    return [f for f in CONVERSATION_FLOWS.values() if f.category == category]


def get_flow_menu_text() -> str:
    """Generate menu text for flow selection."""
    lines = ["**CONVERSATION FLOWS**", "Say a number to select:", ""]

    categories = {
        "make_happy": "📅 MAKE BOOKING - Happy Paths",
        "make_alt": "🔄 MAKE BOOKING - Alternatives",
        "make_payment": "💳 MAKE BOOKING - Payment",
        "lookup": "🔍 LOOKUP BOOKING",
        "cancel": "❌ CANCEL BOOKING",
        "modify": "✏️ MODIFY BOOKING",
    }

    for cat_key, cat_name in categories.items():
        flows = get_flows_by_category(cat_key)
        if flows:
            lines.append(cat_name)
            for flow in sorted(flows, key=lambda f: f.id):
                lines.append(f"  {flow.id}. {flow.name}")
            lines.append("")

    return "\n".join(lines)


@func_description("[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Mock fixtures for testing")
def mock_fixtures(conv: Conversation):
    pass
