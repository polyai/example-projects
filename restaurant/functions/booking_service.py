import copy
import datetime as dt
import re
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor, wait
from enum import StrEnum
from http import HTTPStatus
from zoneinfo import ZoneInfo

import plog
from _gen import *  # <AUTO GENERATED>
from functions.api_utils import ErrorCode, ServiceResponse
from functions.config_utils import (
    DAY_MINUTES,
    get_current_time,
    get_experiences_enabled,
    get_max_party_size,
    get_restaurant_id,
    get_timezone,
    is_write_enabled,
    open_at_minute,
    parse_opening_hours,
)
from functions.provider_utils import (
    ProviderConfigurationError,
    ProviderMode,
    provider_transport,
    resolve_conversation_provider,
    valid_qa_receipt,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator
from requests import Response

TIMEOUT = 8
# Dining area names are cosmetic: the lookup's own timeout, and how long to wait for it
# after the availability call returns.
DINING_AREA_LOOKUP_TIMEOUT = 2.0
DINING_AREA_LOOKUP_WAIT = 0.5
# Availability calls the rest-of-day search makes at once. The proxy behind the OpenTable connector
# can refuse an account's calls beyond 8 at a time, across all its callers, and one refused call
# fails the check.
DAY_SCAN_CALLS_AT_ONCE = 4
# How long to let searches still running end when a failed one has already decided the answer.
UNREAD_SEARCH_WAIT = 0.5
# OpenTable searches at most 180 minutes either side of a time, so these cover a whole day.
DAY_SCAN_TIMES = (dt.time(3), dt.time(9), dt.time(15), dt.time(21))
# Between an area's name and its marketing tagline: " - ", " | ", " – ", " — ".
_AREA_TAGLINE_SEPARATOR = re.compile(r"\s+[-|\u2013\u2014]\s+")


# ---- Agent Config ----
class AuthType(StrEnum):
    BEARER_TOKEN = "bearer_token"
    API_KEY = "api_key"
    OAUTH2 = "oauth2"


class AuthConfig(BaseModel):
    type: AuthType
    token: str | None = None
    api_key: str | None = None
    oauth: dict[str, str] | None = None


class HoursType(StrEnum):
    OPENING_HOURS = "opening_hours"
    KITCHEN_HOURS = "kitchen_hours"
    BAR_HOURS = "bar_hours"
    STAFF_HOURS = "staff_hours"


# Initialize a dict of RestaurantConfig on agent start
class RestaurantConfig(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    # None for a site that takes no bookings; its hours are still served from this config.
    restaurant_id: str | None = None
    auth_config: AuthConfig
    max_party_size: int
    experiences_enabled: bool
    group_id: str | None = None  # for sister locations / cross-selling
    timezone: ZoneInfo
    opening_hours: dict = {}
    kitchen_hours: dict = {}
    bar_hours: dict = {}
    staff_hours: dict = {}


# --- API Requests ---
class Experience(BaseModel):
    id: int
    version: int
    party_size_per_price_type: list | None = None


class CancellationPolicy(BaseModel):
    type: str
    id: str
    amount: int | None = (
        None  # Deposit amount in fractional currency (e.g., $50.49 → 5049). May not always be present in API response.
    )
    denominator: int | None = (
        None  # Currency denominator (e.g., 1 USD = 100). May not always be present.
    )
    currency: str | None = None  # 3-letter currency code. May not always be present.
    deposit_type: str | None = (
        None  # Calculation basis (e.g., PerGuest). May not always be present.
    )


class Availability(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    type: str | None = None
    # maps id to cancellation policy
    cancellation_policies: dict[str, CancellationPolicy] = {}
    # maps dining area to dict that maps experience_id to set of available table types
    # experience_id for non-experience is "standard"
    dining_area_to_table_types: dict[str, dict[str, set[str]]] = {}
    # maps dining area id to OpenTable's own area name, when it returned one
    dining_area_names: dict[str, str] = {}
    experience_ids: set[int] = set()

    # < ----- FIELDS ONLY USED FOR ONLINE AVAILABILTIIES ---- >
    # available booking types (default, experience, etc.)
    available_types: set[str] | None = None


class Customer(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    phone_number: int  # no country code!
    country_code: int
    email: str | None = None

    @field_validator("first_name", "last_name", mode="after")
    @classmethod
    def capitalize(cls, v):
        if v is None:
            return v
        return v[:1].upper() + v[1:]


class CancelBookingRequest(BaseModel):
    restaurant_id: str
    booking_id: str


class CheckAvailabilityRequest(BaseModel):
    restaurant_id: str
    party_size: int = Field(gt=0)
    start_datetime: dt.datetime
    selected_experience_ids: set[int] | None = set()
    table_type: str | None = None
    online_availabilities_enabled: bool | None = False


class LookupBookingsRequest(BaseModel):
    restaurant_id: str
    customer: Customer


class LockBookingSlotRequest(BaseModel):
    restaurant_id: str
    party_size: int
    start_datetime: dt.datetime
    table_type: str | None = None
    experience_id: int | None = None
    # OpenTable's own dining area id (Availability.dining_area_names key). Confirmed
    # by OpenTable's docs: without it, a restaurant with every area/table type
    # assigned can refuse the lock with NoAvailability.
    dining_area_id: int | None = None


class MakeBookingRequest(BaseModel):
    restaurant_id: str
    reservation_token: str
    customer: Customer
    experience: Experience | None = None
    booking_notes: str | None = None
    sms_notifications_enabled: bool | None = False
    table_type: str | None = None
    # OpenTable's own dining area id (Availability.dining_area_names key), when the
    # caller asked for a specific area. Must match the one sent at lock time.
    dining_area_id: int | None = None


class ModifyBookingRequest(BaseModel):
    restaurant_id: str
    booking_id: str
    original_datetime: dt.datetime
    original_party_size: int
    new_datetime: dt.datetime | None = None
    new_party_size: int | None = None
    booking_notes: str | None = None
    # Named on a date, time or party size change to an experience booking: OpenTable refuses
    # the change without it.
    experience: Experience | None = None


class GetActiveExperiencesRequest(BaseModel):
    restaurant_id: str


# --- API Responses ---
class CancelBookingPayload(BaseModel):
    pass


class CheckAvailabilityPayload(BaseModel):
    # an (one) availability that matches all of the caller's requests including time
    exact_availability: Availability | None = None
    # availabilities that match all of the caller's requests, but not the time requested
    # keyed by time
    closest_availabilities: dict[dt.datetime, list[Availability]] = {}
    # all other same-day availabilities keyed by time
    other_availabilities: dict[dt.datetime, list[Availability]] = {}
    # list of closest available times across all availabilities
    # sorted by absolute time delta to the requested time
    closest_available_times: list[dt.datetime] = []
    availabilities_raw: dict[str, Availability] | None = {}


class LookupBookingsPayload(BaseModel):
    # dict of bookings keyed by booking id
    bookings: dict[str, dict]  # This can be empty if no availability


class LockBookingSlotPayload(BaseModel):
    reservation_token: str


class MakeBookingPayload(BaseModel):
    booking: dict


class ModifyBookingPayload(BaseModel):
    updated_booking: dict


class GetActiveExperiencesPayload(BaseModel):
    active_experiences: dict


CancelBookingResponse = ServiceResponse[CancelBookingPayload]
CheckAvailabilityResponse = ServiceResponse[CheckAvailabilityPayload]
LookupBookingsResponse = ServiceResponse[LookupBookingsPayload]
LockBookingSlotResponse = ServiceResponse[LockBookingSlotPayload]
MakeBookingResponse = ServiceResponse[MakeBookingPayload]
ModifyBookingResponse = ServiceResponse[ModifyBookingPayload]
GetActiveExperiencesResponse = ServiceResponse[GetActiveExperiencesPayload]


def nearest_possible_booking_time(
    requested_time: dt.datetime, now: dt.datetime
) -> dt.datetime:
    """The requested time on its nearest quarter hour, moved to the first quarter hour that is
    at least 15 minutes from `now` when it falls before that.

    Both times are naive local times in the restaurant's timezone.
    """
    grace_time = now + dt.timedelta(minutes=15)

    discard = requested_time.minute % 15
    if discard < 8:
        minute = requested_time.minute - discard
    else:
        minute = requested_time.minute + (15 - discard)
    rounded = requested_time.replace(minute=0, second=0, microsecond=0) + dt.timedelta(
        minutes=minute
    )
    if rounded >= grace_time:
        return rounded

    # A grace time exactly on a quarter hour is itself bookable.
    if (
        grace_time.minute % 15 == 0
        and grace_time.second == 0
        and grace_time.microsecond == 0
    ):
        return grace_time
    return grace_time.replace(minute=0, second=0, microsecond=0) + dt.timedelta(
        minutes=((grace_time.minute // 15) + 1) * 15
    )


class BookingService(ABC):
    def __init__(
        self, conv: Conversation, restaurant_config_map: dict[str, RestaurantConfig]
    ):
        self.restaurant_config_map = restaurant_config_map
        self._api_error_reported = False
        self._last_response_malformed = False
        self.conv = conv  # Only for error logging. Please do not abuse conv.state to store variables :(

    def get_restaurant_config(self, restaurant_id: str):
        return self.restaurant_config_map.get(restaurant_id, {})

    def has_hours_type_configured(
        self, restaurant_id: str, hours_type: HoursType
    ) -> bool:
        """Returns True if this hours type has any data configured."""
        cfg = self.get_restaurant_config(restaurant_id)
        if not cfg:
            return False
        hours_config = getattr(cfg, hours_type.value)
        return bool(hours_config)

    # A list on a worker thread's copy of the service, which keeps its API errors for the thread
    # that reads its result (see OpenTableBookingService._submit).
    _held_api_errors: list | None = None
    # The dining area names lookup of the check in progress: every window of the day shares it.
    _names_lookup: Future | None = None

    def _report_api_error(self, error_class):
        if not getattr(self, "_api_error_reported", False):
            self._api_error_reported = True
            if self._held_api_errors is not None:
                self._held_api_errors.append(error_class)
                return
            self.conv.write_metric("API_ERROR", str(error_class))
            # The class only: the details are logged with is_pii=True, which keeps them out of
            # Datadog.
            self.conv.log.error(
                "OpenTable operation failed", error_class=str(error_class)
            )

    def _get_json_from_response(self, res: Response) -> dict:
        self._last_response_malformed = False
        if res is None:
            self._last_response_malformed = True
            self._report_api_error("UpstreamResponseError")
            return {}
        if res.status_code == HTTPStatus.NO_CONTENT and not res.content:
            return {}
        try:
            body = res.json()
            if not isinstance(body, dict):
                raise ValueError("Expected an object response")
            return body
        except Exception as error:
            self._last_response_malformed = True
            self._report_api_error(type(error).__name__)
            self.conv.log.error(
                "OpenTable response unreadable",
                error=str(error),
                response_text=res.text,
                is_pii=True,
            )
            return {}

    def _send_request(
        self,
        base_url: str,
        endpoint: str,
        request_method: str,
        data: dict,
        params: dict,
    ) -> Response | None:
        self._api_error_reported = False
        try:
            self.conv.log.info("Sending API request", method=request_method)

            response = self._make_request(
                conv=self.conv,
                base_url=base_url,
                endpoint=endpoint,
                request_method=request_method,
                data=data,
                params=params,
            )

            if response is None:
                self._report_api_error("UpstreamResponseError")
                return None
            self.conv.log.info(
                "Received API response",
                method=request_method,
                status_code=response.status_code,
                response_ok=response.ok,
            )

            return response
        except Exception as error:
            self._report_api_error(type(error).__name__)
            # The text can quote the request, guest details included: Studio only.
            self.conv.log.error(
                "OpenTable request failed",
                error=str(error),
                method=request_method,
                endpoint=endpoint,
                params=params,
                json=data,
                is_pii=True,
            )
            return None

    def _validate_party_size(
        self, config: RestaurantConfig, party_size: int
    ) -> ErrorCode | None:
        if party_size < 1:
            return ErrorCode.INVALID_GROUP_SIZE
        if party_size > config.max_party_size:
            return ErrorCode.OVER_MAX_GROUP_SIZE
        return None

    def _validate_full_name(self, first_name: str, last_name: str):
        if first_name is None:
            return ErrorCode.MISSING_FIRST_NAME

        if last_name is None:
            return ErrorCode.MISSING_LAST_NAME

        return None

    def _validate_booking_datetime(
        self,
        booking_datetime: dt.datetime,
        restaurant_id: str,
        timezone: ZoneInfo,
    ) -> ErrorCode | None:
        now = get_current_time(self.conv).astimezone(timezone)
        cutoff = now - dt.timedelta(hours=1)
        requested_datetime = booking_datetime

        if requested_datetime.tzinfo is None:
            requested_datetime = requested_datetime.replace(tzinfo=timezone)
        else:
            # convert aware datetime into `timezone`
            requested_datetime = requested_datetime.astimezone(timezone)

        self.conv.log.info("Validating booking datetime", timezone=str(timezone))

        if requested_datetime < cutoff:
            self.conv.log.warning("Validation failed: Date/time in past")
            return ErrorCode.DATE_TIME_IN_PAST

        is_closed = self.is_restaurant_closed(restaurant_id, requested_datetime)
        if is_closed:
            self.conv.log.warning("Validation failed: Restaurant closed")
            return ErrorCode.RESTAURANT_CLOSED

        self.conv.log.info("Booking datetime validation passed")
        return None

    @staticmethod
    def _resolve_display_intervals(
        intervals: list[dict], next_day_intervals: list[dict] | None = None
    ) -> list[dict]:
        """Prepare intervals for display by resolving cross-day spans.

        1. Filters out from_previous_day intervals (they belong to the previous day).
        2. If an interval closes at 23:59 and the next day has a from_previous_day
           interval starting at 00:00, extends the close time to show the full span
           (e.g. Saturday 10:00-23:59 becomes 10:00-02:00 using Sunday's continuation).
           ends_next_day tells an opening of over a day (00:00 to 2am the next day) from
           one that ends at 2am the same day.
        """
        if not intervals:
            return intervals

        current_day = [i for i in intervals if not i.get("from_previous_day")]
        if not current_day:
            return current_day

        if next_day_intervals:
            continuation = next(
                (
                    i
                    for i in next_day_intervals
                    if i.get("from_previous_day") and i["open"] == dt.time(0, 0)
                ),
                None,
            )
            if continuation:
                current_day = [
                    {**i, "close": continuation["close"], "ends_next_day": True}
                    if i["close"] == dt.time(23, 59)
                    else i
                    for i in current_day
                ]

        return current_day

    @staticmethod
    def _merge_midnight_spanning_intervals(intervals: list[dict]) -> list[dict]:
        """Merge pairs of intervals that together span midnight into one display interval.

        A midnight span is stored as two separate intervals:
          - {open: X pm, close: 23:59}  — runs up to midnight
          - {open: 00:00, close: Y am}  — continues after midnight

        These are merged into {open: X pm, close: Y am} so the output reads
        naturally as e.g. "4pm to 2am" rather than "midnight to 2am, and 4pm to midnight".

        Non-midnight-spanning intervals are returned sorted by open time, with the
        merged midnight interval appended last.
        """
        if not intervals:
            return intervals

        before_midnight = next(
            (i for i in intervals if i["close"] == dt.time(23, 59)), None
        )
        after_midnight = next(
            (i for i in intervals if i["open"] == dt.time(0, 0)), None
        )

        if not before_midnight or not after_midnight:
            return sorted(intervals, key=lambda i: i["open"])

        merged = {"open": before_midnight["open"], "close": after_midnight["close"]}
        remaining = [
            i for i in intervals if i is not before_midnight and i is not after_midnight
        ]
        return sorted(remaining, key=lambda i: i["open"]) + [merged]

    def format_opening_intervals_for_llm(self, intervals: list[dict]) -> str:
        """Return opening intervals in an LLM-friendly format with a 24-hour clock.

        Args:
            intervals: A list of dictionaries, each representing a single opening
                interval with the following structure:

                - "open": a datetime.time object indicating the opening time.
                - "close": a datetime.time object indicating the closing time.

        Returns:
            A string containing the formatted intervals, e.g. "17:30 - 22:00;
            22:30 - 01:00", or "Closed" if no intervals are provided.
        """
        if intervals is None:
            return None
        if not intervals:
            return "Closed"

        opening_hours_llm_format = []
        for interval in self._merge_midnight_spanning_intervals(intervals):
            open_time = interval["open"].strftime("%H:%M")
            close_time = interval["close"].strftime("%H:%M")
            opening_hours_llm_format.append(f"{open_time} - {close_time}")

        return "; ".join(opening_hours_llm_format)

    @staticmethod
    def _lookup_special_or_regular_intervals(opening_hours: dict, day: dt.date):
        """The openings that start on this date: its dated entry (YYYY-MM-DD), else its recurrent
        one (MM-DD), else its weekday. An explicit `[]` (closed) is an override too; None when
        the day isn't listed.

        One that runs past midnight closes before it opens (18:00-02:00), also in the JSON
        format, which writes 18:00-23:59 and the rest as the next day's from_previous_day
        interval. A special date without that interval keeps the weekly one, unless the night
        before is special too.
        """
        if not isinstance(opening_hours, dict):
            return None

        def entry(date):
            for key in (date.strftime("%Y-%m-%d"), date.strftime("%m-%d")):
                if key in opening_hours:
                    return opening_hours[key], True
            return opening_hours.get(date.strftime("%A").lower()), False

        intervals, is_special = entry(day)
        next_day = day + dt.timedelta(days=1)
        following, next_is_special = entry(next_day)
        if next_is_special and not is_special:
            weekly = opening_hours.get(next_day.strftime("%A").lower()) or []
            following = [*following, *weekly]
        return BookingService._resolve_display_intervals(intervals, following)

    def get_opening_intervals(
        self,
        restaurant_id: str,
        requested_datetime: dt.datetime,
        hours_type: HoursType,
        llm_friendly_format=False,
    ):
        cfg = self.get_restaurant_config(restaurant_id)
        if not cfg:
            return None

        opening_hours = getattr(cfg, hours_type.value)

        intervals = self._lookup_special_or_regular_intervals(
            opening_hours, requested_datetime
        )

        if llm_friendly_format:
            return self.format_opening_intervals_for_llm(intervals)
        return intervals

    _ALL_DAYS = [
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]

    def get_opening_intervals_regular(
        self,
        restaurant_id: str,
        hours_type: HoursType,
        day_of_week: str | None = None,
        llm_friendly_format=False,
    ):
        """Gets regular opening intervals from Monday to Sunday or a specific day of the week"""
        days_of_week = list(self._ALL_DAYS)

        if day_of_week:
            day_of_week = day_of_week.lower()
            if day_of_week in days_of_week:
                days_of_week = [day_of_week]

        cfg = self.get_restaurant_config(restaurant_id)
        if not cfg:
            return None

        opening_hours = getattr(cfg, hours_type.value)

        if not opening_hours:
            opening_hours = {}

        opening_intervals = {}
        for day in days_of_week:
            opening_interval = opening_hours.get(day)

            if llm_friendly_format:
                next_day = self._ALL_DAYS[(self._ALL_DAYS.index(day) + 1) % 7]
                next_intervals = opening_hours.get(next_day)
                opening_interval = self._resolve_display_intervals(
                    opening_interval, next_intervals
                )
                opening_interval = self.format_opening_intervals_for_llm(
                    opening_interval
                )
                if opening_interval is None:
                    continue
            opening_intervals[day] = opening_interval

        return opening_intervals

    def open_from_night_before(
        self, restaurant_id: str, requested_datetime: dt.datetime
    ) -> bool:
        """Whether the opening that started the day before is still running at the requested
        time, its close included."""
        night_before = self.get_opening_intervals(
            restaurant_id,
            requested_datetime - dt.timedelta(days=1),
            HoursType.OPENING_HOURS,
        )
        minute = requested_datetime.hour * 60 + requested_datetime.minute
        return any(
            minute <= end - DAY_MINUTES for _, end in self._minute_ranges(night_before)
        )

    def is_restaurant_closed(
        self, restaurant_id: str, requested_datetime: dt.datetime
    ) -> bool:
        return self.is_closed_for_window(
            restaurant_id, requested_datetime, dt.timedelta(0)
        )

    def is_closed_for_window(
        self,
        restaurant_id: str,
        window_datetime: dt.datetime,
        window_span: dt.timedelta,
    ) -> bool:
        """True when no opening touches window_datetime +/- window_span on that day: neither
        its own hours nor the end of the night before, their closes included. A day with no
        hours listed is unknown, not closed: the live availability check decides.
        """
        intervals, day_before = (
            self.get_opening_intervals(restaurant_id, day, HoursType.OPENING_HOURS)
            for day in (window_datetime, window_datetime - dt.timedelta(days=1))
        )
        if intervals is None:
            return False
        open_minutes = self._minute_ranges(intervals) + [
            (0, end - DAY_MINUTES)
            for _start, end in self._minute_ranges(day_before)
            if end >= DAY_MINUTES
        ]
        minute = window_datetime.hour * 60 + window_datetime.minute
        span = window_span // dt.timedelta(minutes=1)
        return not any(
            start <= minute + span and end >= minute - span
            for start, end in open_minutes
        )

    def is_staff_unavailable(
        self, restaurant_id: str, requested_datetime: dt.datetime
    ) -> bool:
        """Check if staff are unavailable for call transfers.

        Uses staff_hours if configured for this day/date, otherwise falls back to
        opening_hours. This allows transfers during prep/cleanup times even when
        restaurant is closed. Today's hours count, and yesterday's past midnight
        (open_at_minute); a day missing from filled-in hours is closed.
        """
        cfg = self.get_restaurant_config(restaurant_id)
        tables = [
            (getattr(cfg, t.value, None) if cfg else None) or {}
            for t in (HoursType.OPENING_HOURS, HoursType.STAFF_HOURS)
        ]
        if not any(any(table.values()) for table in tables):
            return False  # no day with an open time: unknown, never out of hours
        yesterday = requested_datetime - dt.timedelta(days=1)
        return not open_at_minute(
            self._minute_ranges(
                self._staff_or_opening(restaurant_id, requested_datetime)
            ),
            self._minute_ranges(self._staff_or_opening(restaurant_id, yesterday)),
            requested_datetime.hour * 60 + requested_datetime.minute,
        )

    def _staff_or_opening(self, restaurant_id: str, day: dt.datetime) -> list:
        """A day's staff intervals, or its opening intervals when staff_hours has no entry for
        it. [] for a closed day, or a day missing from the hours."""
        staff = self.get_opening_intervals(restaurant_id, day, HoursType.STAFF_HOURS)
        if staff is not None:
            return staff
        return (
            self.get_opening_intervals(restaurant_id, day, HoursType.OPENING_HOURS)
            or []
        )

    @staticmethod
    def _minute_ranges(intervals) -> list[tuple[int, int]]:
        """Interval dicts as day_ranges minutes: a close at 23:59 (the JSON format's "to
        midnight") is midnight, and a close at or before the open is past midnight."""
        ranges = []
        for interval in intervals or []:
            start = interval["open"].hour * 60 + interval["open"].minute
            end = interval["close"].hour * 60 + interval["close"].minute
            if interval.get("ends_next_day") or end <= start:
                end += DAY_MINUTES
            elif interval["close"] == dt.time(23, 59):
                end = DAY_MINUTES
            ranges.append((start, end))
        return ranges

    def get_staff_hours_natural_language(
        self, restaurant_id: str, requested_datetime: dt.datetime
    ) -> str:
        """Return staff opening hours for a given day in natural language (e.g. '9am to 5pm').

        Uses staff_hours if configured, otherwise falls back to opening_hours.
        Returns an empty string if no hours are configured for the day.
        """
        staff_intervals = self.get_opening_intervals(
            restaurant_id, requested_datetime, HoursType.STAFF_HOURS
        )
        if staff_intervals is None:
            staff_intervals = self.get_opening_intervals(
                restaurant_id, requested_datetime, HoursType.OPENING_HOURS
            )

        if not staff_intervals:
            return ""

        def _format_time(t: dt.time) -> str:
            if t == dt.time(0, 0):
                return "midnight"
            period = "am" if t.hour < 12 else "pm"
            hour_12 = t.hour % 12 or 12
            if t.minute:
                return f"{hour_12}:{t.minute:02d}{period}"
            return f"{hour_12}{period}"

        parts = []
        intervals = self._merge_midnight_spanning_intervals(staff_intervals)
        for interval, (start, end) in zip(
            intervals, self._minute_ranges(intervals), strict=True
        ):
            if start == 0 and end >= DAY_MINUTES:
                parts.append("all day")
                continue
            open_str = _format_time(interval["open"])
            close_str = _format_time(interval["close"])
            parts.append(f"{open_str} to {close_str}")

        return ", ".join(parts)

    def _get_nearest_possible_booking_time(
        self, requested_time: dt.datetime, timezone: ZoneInfo
    ) -> dt.datetime:
        now = get_current_time(self.conv).astimezone(timezone).replace(tzinfo=None)
        return nearest_possible_booking_time(requested_time, now)

    # --- Abstract methods ---
    @abstractmethod
    def _make_request(
        self,
        conv: Conversation,
        base_url: str,
        endpoint: str,
        request_method: str,
        data: dict,
        params: str,
    ):
        pass

    @abstractmethod
    def cancel_booking(self, request: CancelBookingRequest) -> CancelBookingResponse:
        pass

    @abstractmethod
    def check_availability(
        self, request: CheckAvailabilityRequest
    ) -> CheckAvailabilityResponse:
        """Returns information related to the requested time if
        availability is found. Otherwise, returns all availability
        on the same requested date.
        """

    @abstractmethod
    def lookup_bookings(self, request: LookupBookingsRequest) -> LookupBookingsResponse:
        pass

    @abstractmethod
    def lock_booking_slot(
        self, request: LockBookingSlotRequest
    ) -> LockBookingSlotResponse:
        pass

    @abstractmethod
    def make_booking(self, request: MakeBookingRequest) -> MakeBookingResponse:
        pass

    @abstractmethod
    def modify_booking(self, request: ModifyBookingRequest) -> ModifyBookingResponse:
        pass


class OpenTableBookingService(BookingService):
    MAX_AVAILABILITY_WINDOW_MINUTES = 180

    class TableType(StrEnum):
        default = "default"
        highTop = "highTop"
        outdoor = "outdoor"
        bar = "bar"
        counter = "counter"

        @classmethod
        def is_valid(cls, value: str) -> bool:
            return isinstance(value, str) and value in cls._value2member_map_

    def __init__(
        self,
        conv: Conversation,
        restaurant_config_map: dict[str, RestaurantConfig],
        account_id: str | None = None,
        project_id: str | None = None,
        transport=None,
    ):
        self.BASE_URL_V1 = "https://platform.opentable.com/inhouse/v1"
        self.BASE_URL_V2 = "https://platform.opentable.com"
        # provider_utils.provider_transport: the OpenTable connector, else the integration.
        self.transport = transport
        super().__init__(conv, restaurant_config_map)

    def _make_request(
        self,
        conv: Conversation,
        base_url: str,
        endpoint: str,
        request_method: str,
        data: dict,
        params: str,
    ):
        conv.log.info("OpenTable API call - REQUEST", method=request_method)

        if self.transport is not None:
            res = self.transport.request(
                base_url=base_url,
                endpoint=endpoint,
                method=request_method,
                data=data,
                params=params,
            )
        else:
            raise ProviderConfigurationError(
                "OpenTable calls need a provider transport"
            )

        conv.log.info(
            "OpenTable API call - RESPONSE",
            method=request_method,
            status_code=res.status_code,
            response_ok=res.ok,
        )
        # Request and response carry guest details: kept in Studio, withheld from Datadog.
        conv.log.info(
            "OpenTable API call - details",
            method=request_method,
            endpoint=endpoint,
            params=params,
            json=data,
            status_code=res.status_code,
            response_text=res.text,
            is_pii=True,
        )

        return res

    def _map_common_error_codes(self, res: Response, body: dict) -> ErrorCode | None:
        if res.ok:
            return None
        errors = (body or {}).get("errors", [])
        if not isinstance(errors, list) or any(
            not isinstance(e, dict)
            or ("code" in e and not isinstance(e["code"], str))
            or ("message" in e and not isinstance(e["message"], str))
            for e in errors
        ):
            self._report_api_error("UpstreamSchemaError")
            return ErrorCode.API_EXCEPTION
        error_codes = {
            e.get("code") for e in errors if isinstance(e, dict) and "code" in e
        }
        if res.status_code in {
            HTTPStatus.BAD_REQUEST,
            HTTPStatus.NOT_FOUND,
            HTTPStatus.CONFLICT,
        }:
            if error_codes & {ErrorCode.NO_AVAILABILITY, "SlotUnavailable"}:
                return ErrorCode.NO_AVAILABILITY
            if error_codes & {ErrorCode.INVALID_RID_OR_RES_ID, "ReservationNotFound"}:
                return ErrorCode.INVALID_RID_OR_RES_ID

        if res.status_code == HTTPStatus.UNAUTHORIZED:
            self.conv.log.error("Invalid or expired token", status_code=res.status_code)
            self._report_api_error("UpstreamAuthorizationError")
            return ErrorCode.INVALID_TOKEN
        if res.status_code == HTTPStatus.FORBIDDEN:
            if error_codes and ErrorCode.REDIRECT_TO_HOST in error_codes:
                self.conv.log.error(
                    "Human intervention required", status_code=res.status_code
                )
                return ErrorCode.REDIRECT_TO_HOST
            self.conv.log.error(
                "Permission denied - credentials lack access to this restaurant",
                status_code=res.status_code,
            )
            self._report_api_error("UpstreamAuthorizationError")
            return ErrorCode.PERMISSION_DENIED
        if not errors:
            self._report_api_error("UpstreamHTTPError")
            return ErrorCode.API_EXCEPTION
        if res.status_code == HTTPStatus.BAD_REQUEST:
            # A change to a past reservation comes back as 400 CannotModifyReservationInPast.
            invalid_or_missing_arg_errors = {
                e
                for e in ErrorCode
                if any(
                    error_str in e.value
                    for error_str in (
                        "Missing",
                        "Illegal",
                        "Invalid",
                        "Enabled",
                        "CannotModify",
                    )
                )
            }
            # In the order OpenTable listed them.
            for e in (error.get("code") for error in errors):
                if e in invalid_or_missing_arg_errors:
                    return ErrorCode(e)
        if res.status_code == HTTPStatus.CONFLICT:
            if ErrorCode.REDIRECT_TO_HOST in error_codes:
                self.conv.log.warning(
                    "Human intervention required", status_code=res.status_code
                )
                return ErrorCode.REDIRECT_TO_HOST
        self.conv.log.error("Unexpected error")
        self._report_api_error("UpstreamHTTPError")
        return ErrorCode.API_EXCEPTION

    def _validate_table_type(self, table_type: str) -> ErrorCode:
        if table_type is None or OpenTableBookingService.TableType.is_valid(table_type):
            return

        return ErrorCode.INVALID_TABLE_TYPE

    def cancel_booking(self, request: CancelBookingRequest) -> CancelBookingResponse:
        endpoint = f"booking/{request.restaurant_id}/reservations/{request.booking_id}"
        res = self._send_request(
            base_url=self.BASE_URL_V1,
            endpoint=endpoint,
            request_method="DELETE",
            data={},
            params={},
        )

        if res is None:
            return CancelBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        body = self._get_json_from_response(res)
        if self._last_response_malformed:
            return CancelBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        if res.ok:
            return CancelBookingResponse(success=True)

        error_code = self._map_common_error_codes(res, body)
        return CancelBookingResponse(success=False, error_code=error_code)

    def _validate_availability_request(
        self,
        restaurant_config: dict,
        request: CheckAvailabilityRequest,
        skip_restaurant_closed_check: bool = False,
    ) -> CheckAvailabilityResponse | None:
        if not restaurant_config:
            self.conv.log.error("Restaurant config not found")
            return CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.INVALID_RID_OR_RES_ID
            )

        # Validate party size
        party_size_error = self._validate_party_size(
            restaurant_config, request.party_size
        )
        if party_size_error:
            self.conv.log.warning(
                "Party size validation failed", error_code=party_size_error
            )
            return CheckAvailabilityResponse(success=False, error_code=party_size_error)

        # Validate booking datetime
        datetime_error = self._validate_booking_datetime(
            request.start_datetime, request.restaurant_id, restaurant_config.timezone
        )
        if datetime_error:
            # Skip restaurant-closed check when scanning for availability
            if (
                skip_restaurant_closed_check
                and datetime_error == ErrorCode.RESTAURANT_CLOSED
            ):
                self.conv.log.info(
                    "Skipping restaurant-closed check for availability scanning"
                )
            else:
                self.conv.log.warning(
                    "Booking datetime validation failed", error_code=datetime_error
                )
                return CheckAvailabilityResponse(
                    success=False, error_code=datetime_error
                )

        # Validate table type
        table_type_error = self._validate_table_type(request.table_type)
        if table_type_error:
            self.conv.log.warning(
                "Table type validation failed", error_code=table_type_error
            )
            return CheckAvailabilityResponse(success=False, error_code=table_type_error)

    def _fetch_availability(
        self, base_url: str, endpoint: str, params: dict
    ) -> tuple[dict, CheckAvailabilityResponse | None]:
        """GET availability from one of the two APIs.

        Returns (body, None) when the call succeeded, or ({}, response) with the response to
        return as is: a failure, or an empty success when the API reports no availability.
        """
        self.conv.log.info("Preparing API request")

        res = self._send_request(
            base_url=base_url,
            endpoint=endpoint,
            request_method="GET",
            data={},
            params=params,
        )

        if res is None:
            self.conv.log.error("API request returned None")
            return {}, CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        body = self._get_json_from_response(res)
        if self._last_response_malformed:
            return {}, CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        self.conv.log.info(
            "Processing API response", status_code=res.status_code, response_ok=res.ok
        )

        error_code = self._map_common_error_codes(res, body)

        if not res.ok:
            self.conv.log.warning(
                "API request not successful",
                status_code=res.status_code,
                error_code=error_code,
            )

            if error_code == ErrorCode.NO_AVAILABILITY:
                self.conv.log.info("No availability found (expected)")
                return {}, CheckAvailabilityResponse(
                    success=True,
                    data=CheckAvailabilityPayload(
                        closest_availabilities={},
                        other_availabilities={},
                        closest_available_times=[],
                    ),
                )

            return {}, CheckAvailabilityResponse(success=False, error_code=error_code)

        return body, None

    @staticmethod
    def _is_no_times_answer(body: dict) -> bool:
        """True for OpenTable's answer that it has no times for the request: no
        times_available (null or left out), no times, and a list of reasons, which can be
        empty."""
        reasons = body.get("no_availability_reasons")
        return (
            body.get("times_available") is None
            and body.get("times") in (None, [])
            and isinstance(reasons, list)
            and all(isinstance(reason, str) for reason in reasons)
        )

    # OpenTable's own dining area names come from a separate endpoint (availability has
    # ids and table types only). Areas don't change mid-call, so names are cached per
    # restaurant; a failed lookup isn't cached, so the next check retries it.

    def _cached_dining_area_names(self, restaurant_id: str) -> dict[str, str] | None:
        cache = self.conv.state.get("dining_area_names_cache")
        names = cache.get(restaurant_id) if isinstance(cache, dict) else None
        return names if isinstance(names, dict) else None

    def _fetch_dining_area_names(self, restaurant_id: str) -> dict[str, str] | None:
        """Area id -> name from OpenTable, or None when the lookup failed.

        Runs on a worker thread, so it must not touch conv.state. It calls _make_request
        directly: a failed lookup is cosmetic, not an API error worth a metric.
        """
        names: dict[str, str] = {}
        try:
            res = self._make_request(
                conv=self.conv,
                base_url=self.BASE_URL_V2,
                endpoint=f"v2/availability-metadata/{restaurant_id}",
                request_method="GET",
                data={},
                params={},
            )
            if res is None or not res.ok:
                return None
            body = res.json()
            data = body.get("data") if isinstance(body, dict) else None
            areas = data.get("dining_areas") if isinstance(data, dict) else None
            if not isinstance(areas, list):
                self.conv.log.warning(
                    "Dining area names response had no dining_areas list"
                )
                return None
            for area in areas:
                if not isinstance(area, dict) or area.get("active") is False:
                    continue
                area_id = area.get("id")
                area_name = area.get("name")
                if isinstance(area_name, str):
                    area_name = _AREA_TAGLINE_SEPARATOR.split(area_name)[0].strip()
                if area_id is not None and area_name:
                    names[str(area_id)] = area_name
        except Exception as error:
            self.conv.log.warning(
                "Dining area name lookup failed; falling back to guessed labels",
                error_class=type(error).__name__,
            )
            return None
        return names

    def _start_dining_area_names(
        self, restaurant_id: str, executor: ThreadPoolExecutor
    ):
        """(cached names, future): the lookup runs alongside the availability call."""
        cached = self._cached_dining_area_names(restaurant_id)
        if cached is not None:
            return cached, None
        if self._names_lookup is None:
            self._names_lookup = executor.submit(
                plog.set_context_in_thread(self._fetch_dining_area_names), restaurant_id
            )
        return None, self._names_lookup

    def _finish_dining_area_names(
        self, restaurant_id: str, cached, future
    ) -> dict[str, str]:
        """The names, waiting only briefly for the lookup. Cosmetic: never costs the booking."""
        if cached is not None:
            return cached
        try:
            names = future.result(timeout=DINING_AREA_LOOKUP_WAIT)
        except Exception:
            return {}
        if names is None:
            return {}
        if self._held_api_errors is not None:
            # On a worker thread, which can outlive the check: check_availability caches them.
            return names
        cache = self.conv.state.get("dining_area_names_cache")
        cache = cache if isinstance(cache, dict) else {}
        cache[restaurant_id] = names
        self.conv.state.dining_area_names_cache = cache
        return names

    def _get_online_availabilities(
        self, restaurant_config: dict, request: CheckAvailabilityRequest
    ) -> CheckAvailabilityResponse:
        """Gets list of availabilities from the consumer API.
        Do not use to get standard CheckAvailabilityResponse. This is an internal
        function to cross check the availabilities returned by the v1 and v2 APIs.

        Assumes CheckAvailabilityRequest is valid.
        """
        self.conv.log.info("Getting online availabilities")

        # Call API
        endpoint = f"availability/{request.restaurant_id}"
        params = {
            "party_size": request.party_size,
            "start_date_time": request.start_datetime.strftime("%Y-%m-%dT%H:%M"),
            "forward_minutes": self.MAX_AVAILABILITY_WINDOW_MINUTES,
            "backward_minutes": self.MAX_AVAILABILITY_WINDOW_MINUTES,
            "include_experiences": restaurant_config.experiences_enabled,
            "include_credit_card_results": True,
        }

        body, early_response = self._fetch_availability(
            self.BASE_URL_V2, endpoint, params
        )
        if early_response:
            return early_response

        available_times = body.get("times_available")
        if self._is_no_times_answer(body):
            available_times = []
        elif not isinstance(available_times, list) or any(
            not isinstance(item, dict) for item in available_times
        ):
            self._report_api_error("UpstreamSchemaError")
            return CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )
        try:
            availabilities_raw = {
                available_time.get("time"): Availability(
                    available_types=set(available_time.get("availabilityType", [])),
                    experience_ids={
                        experience.get("id")
                        for experience in available_time.get("experiences", [])
                    },
                )
                for available_time in available_times
            }
            # Rejects a slot with no time, too.
            data = CheckAvailabilityPayload(availabilities_raw=availabilities_raw)
        except (AttributeError, TypeError, ValueError):
            self._report_api_error("UpstreamSchemaError")
            return CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        result = CheckAvailabilityResponse(success=True, data=data)

        self.conv.log.info("Online availability check completed")

        return result

    @staticmethod
    def _policy_from(raw: dict) -> CancellationPolicy:
        return CancellationPolicy(
            type=raw.get("type"),
            id=raw.get("id"),
            amount=raw.get("amount"),
            denominator=raw.get("denominator"),
            currency=raw.get("currency"),
            deposit_type=raw.get("depositType"),
        )

    def _opens_on_requested_day(self, request: CheckAvailabilityRequest) -> bool:
        """True when the restaurant opens at some point on the requested day.

        Shut at the requested time (e.g. between lunch and dinner), it is then searched
        around that time and through the rest of its day. Shut all day, it stays closed,
        and so does a day whose only hours are the night before running past midnight.
        """
        return bool(
            self.get_opening_intervals(
                request.restaurant_id, request.start_datetime, HoursType.OPENING_HOURS
            )
        )

    def _check_availability_within_window(
        self,
        request: CheckAvailabilityRequest,
        skip_restaurant_closed_check: bool = False,
    ) -> CheckAvailabilityResponse:
        # Validate request args
        self.conv.log.info("Starting availability check")

        restaurant_config = self.get_restaurant_config(request.restaurant_id)

        if error_response := self._validate_availability_request(
            restaurant_config, request, skip_restaurant_closed_check
        ):
            return error_response

        requested_datetime = self._get_nearest_possible_booking_time(
            request.start_datetime, restaurant_config.timezone
        )

        self.conv.log.info("Adjusted datetime for booking")

        # Call API
        endpoint = f"availability/{request.restaurant_id}"
        params = {
            "party_size": request.party_size,
            "start_date_time": requested_datetime.strftime("%Y-%m-%dT%H:%M"),
            "forward_minutes": self.MAX_AVAILABILITY_WINDOW_MINUTES,
            "backward_minutes": self.MAX_AVAILABILITY_WINDOW_MINUTES,
            "include_experiences": restaurant_config.experiences_enabled,
        }

        # The dining area names and the online availabilities load alongside the in-house call.
        executor = ThreadPoolExecutor(max_workers=2)
        online_future = None
        try:
            cached_names, names_future = self._start_dining_area_names(
                request.restaurant_id, executor
            )
            if request.online_availabilities_enabled:
                online_future = self._submit(
                    executor,
                    "_get_online_availabilities",
                    restaurant_config=restaurant_config,
                    request=request,
                )
            body, early_response = self._fetch_availability(
                self.BASE_URL_V1, endpoint, params
            )
            if early_response:
                return early_response
            dining_area_names_by_id = self._finish_dining_area_names(
                request.restaurant_id, cached_names, names_future
            )
        finally:
            # When the in-house call failed nobody reads the online search. It gets a moment to
            # end, as it writes to the conversation log, but a slow one never holds up the answer.
            if online_future:
                wait([online_future], timeout=UNREAD_SEARCH_WAIT)
            executor.shutdown(wait=False)

        times = body.get("times")
        slots = body.get("times_available")
        if self._is_no_times_answer(body):
            times, slots = [], []
        elif (
            not isinstance(times, list)
            or any(not isinstance(time, str) for time in times)
            or not isinstance(slots, list)
            or any(not isinstance(slot, dict) for slot in slots)
        ):
            self._report_api_error("UpstreamSchemaError")
            return CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )
        available_times: set[str] = set(times)
        try:
            closest_available_times: list[dt.datetime] = [
                dt.datetime.strptime(s, "%Y-%m-%dT%H:%M") for s in available_times
            ]
        except ValueError:
            self._report_api_error("UpstreamSchemaError")
            return CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        filtered_times: dict[str, Availability] = {}
        if online_future:
            # Only now: when both calls fail, the in-house failure is the answer
            online_availabilities_response = self._read(online_future)
            if not online_availabilities_response.success:
                return online_availabilities_response

            online_availabilities = (
                online_availabilities_response.data.availabilities_raw
            )

            filtered_times = {
                k: v for k, v in online_availabilities.items() if k in available_times
            }

            self.conv.log.info("Removing times not found in online availabilities")

            closest_available_times: list[dt.datetime] = [
                dt.datetime.strptime(s, "%Y-%m-%dT%H:%M") for s in filtered_times
            ]

        closest_available_times.sort(key=lambda dt: abs(dt - requested_datetime))

        try:
            return self._sort_slots(
                request,
                requested_datetime,
                slots,
                filtered_times,
                dining_area_names_by_id,
                closest_available_times,
            )
        except (AttributeError, KeyError, TypeError, ValueError):
            self._report_api_error("UpstreamSchemaError")
            return CheckAvailabilityResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

    def _sort_slots(
        self,
        request: CheckAvailabilityRequest,
        requested_datetime: dt.datetime,
        slots: list[dict],
        filtered_times: dict[str, Availability],
        dining_area_names_by_id: dict[str, str],
        closest_available_times: list[dt.datetime],
    ) -> CheckAvailabilityResponse:
        """OpenTable's slots as the exact, closest and other availabilities.

        filtered_times is the online availability by time, read only when the request asks for
        the online check. A slot that can't be read raises.
        """
        self.conv.log.info("Processing availability data")

        closest_availabilities = defaultdict(list)
        other_availabilities = defaultdict(list)
        exact_availability = None

        requested_type = "Experience" if request.selected_experience_ids else "Standard"
        # With no table type asked for, any free table counts (a high-top-only time is
        # still available); a table type that was asked for, "default" included, must match
        requested_table = request.table_type or None

        self.conv.log.info("Filtering availability")

        # if a field isn't specified, then it should be default
        for availability in slots:
            time_str = availability.get("time")
            time = dt.datetime.strptime(time_str, "%Y-%m-%dT%H:%M")

            # time not shown in online availabilities
            if request.online_availabilities_enabled and time_str not in filtered_times:
                continue

            for availability_type in availability.get("availability_types", []):
                if request.online_availabilities_enabled:
                    filtered_availability: Availability = filtered_times[time_str]
                    if (
                        availability_type.get("type")
                        not in filtered_availability.available_types
                    ):
                        self.conv.log.info(
                            "Filtering out availability because availability type is not present in online availabilities"
                        )
                        continue

                cancellation_policies = {}

                # Build mapping of ids to cancellation policy
                # For standard bookings, check cancellationPolicy (singular)
                standard_policy = availability_type.get("cancellationPolicy")
                if standard_policy and standard_policy.get("type"):
                    cancellation_policies["default"] = self._policy_from(
                        standard_policy
                    )

                # For experience bookings, check experienceCancellationPolicy (plural)
                for policy in availability_type.get("experienceCancellationPolicy", []):
                    cancellation_policy_experience_id = policy.get("experienceId")

                    if (
                        request.online_availabilities_enabled
                        and cancellation_policy_experience_id
                        not in filtered_availability.experience_ids
                    ):
                        self.conv.log.info(
                            "Filtering out experience as it is not present in online availabilities"
                        )
                        continue

                    if cancellation_policy_experience_id is not None:
                        cancellation_policy_experience_id = str(
                            cancellation_policy_experience_id
                        )
                    cancellation_policies[cancellation_policy_experience_id] = (
                        self._policy_from(policy)
                    )

                for table in availability_type.get("diningArea", []):
                    # build mapping of ids to table types available
                    dining_area_to_table_types = defaultdict(lambda: defaultdict(set))
                    dining_area_names: dict[str, str] = {}
                    all_experience_ids = table.get("experience_ids", set())

                    if request.online_availabilities_enabled and all_experience_ids:
                        all_experience_ids = (
                            set(all_experience_ids)
                            & filtered_availability.experience_ids
                        )
                        if len(all_experience_ids) == 0:
                            # experience ID not found in online availability and
                            # therefore removed
                            continue

                    area_id = str(table.get("id"))
                    area_name = dining_area_names_by_id.get(area_id)
                    if area_name:
                        dining_area_names[area_id] = area_name

                    for id in all_experience_ids or ["standard"]:
                        for table_type in table.get("table_type", []):
                            dining_area_to_table_types[area_id][str(id)].add(table_type)

                    parsed_availability = Availability(
                        type=availability_type.get("type"),
                        cancellation_policies=cancellation_policies,
                        dining_area_to_table_types=dining_area_to_table_types,
                        dining_area_names=dining_area_names,
                        experience_ids=all_experience_ids,
                    )

                    # exact match found
                    if (
                        availability_type.get("type") == requested_type
                        and (
                            not request.selected_experience_ids
                            or any(
                                e_id in request.selected_experience_ids
                                for e_id in all_experience_ids
                            )
                        )
                        and (
                            requested_table is None
                            or requested_table in table.get("table_type", [])
                        )
                    ):
                        if time != requested_datetime:
                            closest_availabilities[time].append(parsed_availability)
                        elif exact_availability is None:
                            exact_availability = parsed_availability
                        else:
                            # One Availability per dining area: add this area to the match
                            merged = exact_availability.dining_area_to_table_types
                            new_areas = parsed_availability.dining_area_to_table_types
                            for area_id, area_slots in new_areas.items():
                                area = merged.setdefault(area_id, {})
                                for slot_key, table_types in area_slots.items():
                                    area.setdefault(slot_key, set()).update(table_types)
                            exact_availability.dining_area_names.update(
                                parsed_availability.dining_area_names
                            )
                            exact_availability.experience_ids |= (
                                parsed_availability.experience_ids
                            )
                            exact_availability.cancellation_policies.update(
                                parsed_availability.cancellation_policies
                            )
                    else:
                        other_availabilities[time].append(parsed_availability)

        result = CheckAvailabilityResponse(
            success=True,
            data=CheckAvailabilityPayload(
                exact_availability=exact_availability,
                closest_availabilities=closest_availabilities,
                other_availabilities=other_availabilities,
                closest_available_times=closest_available_times,
            ),
        )

        self.conv.log.info("Availability check completed")

        return result

    def _submit(
        self, executor: ThreadPoolExecutor, method_name: str, *args, **kwargs
    ) -> Future:
        """Run one of this service's methods on a worker thread. Get its result with _read.

        It runs on a copy of the service, because a request's error flags
        (_last_response_malformed, _api_error_reported) are kept on the service and calls
        running side by side must not read each other's.
        """
        worker = copy.copy(self)
        worker._held_api_errors = []

        def run():
            return getattr(worker, method_name)(
                *args, **kwargs
            ), worker._held_api_errors

        return executor.submit(plog.set_context_in_thread(run))

    def _read(self, future: Future) -> CheckAvailabilityResponse:
        """A _submit result. Its API errors are reported here, so a check that fails reports the
        one that failed it, and an answer that is never read reports nothing."""
        response, api_errors = future.result()
        for error_class in api_errors:
            self._report_api_error(error_class)
        return response

    def _check_windows(
        self, request: CheckAvailabilityRequest, windows: list[dt.datetime]
    ) -> Iterator[CheckAvailabilityResponse]:
        """The request searched around each of these times, side by side, in the order given."""
        calls_per_window = 2 if request.online_availabilities_enabled else 1
        executor = ThreadPoolExecutor(
            max_workers=DAY_SCAN_CALLS_AT_ONCE // calls_per_window
        )
        futures = [
            self._submit(
                executor,
                "_check_availability_within_window",
                request.model_copy(update={"start_datetime": window}),
                # Search even when closed at the window's own time
                skip_restaurant_closed_check=True,
            )
            for window in windows
        ]
        try:
            for future in futures:
                yield self._read(future)
        finally:
            # Reached early when a window failed, which ends the check: windows not started yet
            # are dropped, and a slow one never holds up that answer.
            executor.shutdown(wait=False, cancel_futures=True)
            wait([f for f in futures if not f.cancelled()], timeout=UNREAD_SEARCH_WAIT)

    def check_availability(
        self, request: CheckAvailabilityRequest
    ) -> CheckAvailabilityResponse:
        self._names_lookup = None
        availability_within_req_window: CheckAvailabilityResponse = (
            self._check_availability_within_window(
                request,
                skip_restaurant_closed_check=self._opens_on_requested_day(request),
            )
        )

        # either there was an error with the API request or we found availability
        if (
            not availability_within_req_window.success
            or availability_within_req_window.data.exact_availability
            or availability_within_req_window.data.closest_availabilities
            or availability_within_req_window.data.other_availabilities
        ):
            return availability_within_req_window

        original_requested_datetime = request.start_datetime
        restaurant_config = self.get_restaurant_config(request.restaurant_id)
        now_in_restaurant_tz = get_current_time(self.conv).astimezone(
            restaurant_config.timezone
        )
        # The request above already searched the window around this time and found nothing
        first_window_datetime = self._get_nearest_possible_booking_time(
            original_requested_datetime, restaurant_config.timezone
        )

        window_span = dt.timedelta(minutes=self.MAX_AVAILABILITY_WINDOW_MINUTES)
        windows_to_check: list[dt.datetime] = []
        for time_to_check in DAY_SCAN_TIMES:
            window_datetime = dt.datetime.combine(
                request.start_datetime.date(), time_to_check
            )
            window_datetime_aware = window_datetime.replace(
                tzinfo=restaurant_config.timezone
            )
            if window_datetime_aware <= now_in_restaurant_tz:
                # A window that has started still covers the rest of its span (after 15:00,
                # the 15:00 window is the only one that sees 15:00-18:00), so scan from now.
                if window_datetime_aware + window_span <= now_in_restaurant_tz:
                    continue
                window_datetime = now_in_restaurant_tz.replace(tzinfo=None)
            # The window search moves its time to the earliest bookable slot (15 minutes'
            # notice), so use that same time here: an exact match is kept under it below.
            window_datetime = self._get_nearest_possible_booking_time(
                window_datetime, restaurant_config.timezone
            )
            if window_datetime.date() != original_requested_datetime.date():
                continue
            if window_datetime == first_window_datetime:
                # Same window as the request above (a 21:00 ask, or "now" in a started window)
                continue
            if self.is_closed_for_window(
                request.restaurant_id, window_datetime, window_span
            ):
                # Shut for the whole window (e.g. 00:00-06:00), so OpenTable has nothing there
                self.conv.log.info(
                    "Skipping window outside opening hours",
                    window_datetime=window_datetime.isoformat(),
                )
                continue
            windows_to_check.append(window_datetime)

        closest_available_times = set()
        closest_availabilities = defaultdict(list)
        other_availabilities = defaultdict(list)

        # Read in the order of the day, whichever window answered first
        for window_datetime, availability_response in zip(
            windows_to_check,
            self._check_windows(request, windows_to_check),
            strict=True,
        ):
            if self._names_lookup and self._names_lookup.done():
                # Too slow for the first window, but in time for the rest of the day
                self._finish_dining_area_names(
                    request.restaurant_id,
                    self._cached_dining_area_names(request.restaurant_id),
                    self._names_lookup,
                )

            if not availability_response.success:
                return availability_response

            window = availability_response.data

            # A slot at the window's own time comes back as the exact match, not as a
            # closest time, so keep it (otherwise a free 21:00 is never offered).
            if (
                window.exact_availability
                and window_datetime not in closest_available_times
            ):
                closest_availabilities[window_datetime] = [window.exact_availability]

            # TODO: refactor
            for time_slot, availabilities in window.closest_availabilities.items():
                if time_slot in closest_available_times:
                    continue
                closest_availabilities[time_slot] = availabilities

            for time_slot, availabilities in window.other_availabilities.items():
                if time_slot in closest_available_times:
                    continue
                other_availabilities[time_slot] = availabilities

            closest_available_times.update(window.closest_available_times)

        closest_available_times = list(closest_available_times)
        closest_available_times.sort(
            key=lambda dt: abs(dt - original_requested_datetime)
        )

        return CheckAvailabilityResponse(
            success=True,
            data=CheckAvailabilityPayload(
                exact_availability=None,
                closest_availabilities=closest_availabilities,
                other_availabilities=other_availabilities,
                closest_available_times=closest_available_times,
            ),
        )

    def lookup_bookings(self, request: LookupBookingsRequest) -> LookupBookingsResponse:
        restaurant_config = self.get_restaurant_config(request.restaurant_id)

        if not restaurant_config:
            return LookupBookingsResponse(
                success=False, error_code=ErrorCode.INVALID_RID_OR_RES_ID
            )

        endpoint = f"booking/{restaurant_config.restaurant_id}/reservations/search"
        data = {
            "phone_number": {
                "number": str(request.customer.phone_number),
                "country_code": request.customer.country_code,
            }
        }

        res = self._send_request(
            base_url=self.BASE_URL_V1,
            endpoint=endpoint,
            request_method="POST",
            data=data,
            params={},
        )

        if res is None:
            return LookupBookingsResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        body = self._get_json_from_response(res)
        if self._last_response_malformed:
            return LookupBookingsResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        if res.ok:
            bookings = body.get("reservations")
            if not isinstance(bookings, list) or any(
                not isinstance(b, dict)
                or not isinstance(b.get("reservation_id"), (str, int))
                or isinstance(b.get("reservation_id"), bool)
                or not str(b.get("reservation_id"))
                for b in bookings
            ):
                self._report_api_error("UpstreamSchemaError")
                return LookupBookingsResponse(
                    success=False, error_code=ErrorCode.API_EXCEPTION
                )
            booking_id_to_booking = {}

            for booking in bookings:
                reservation_id = str(booking["reservation_id"])
                booking_id_to_booking[reservation_id] = {
                    **booking,
                    "reservation_id": reservation_id,
                }

            return LookupBookingsResponse(
                success=True, data=LookupBookingsPayload(bookings=booking_id_to_booking)
            )

        error_code = self._map_common_error_codes(res, body)
        return LookupBookingsResponse(success=False, error_code=error_code)

    def lock_booking_slot(
        self, request: LockBookingSlotRequest
    ) -> LockBookingSlotResponse:
        restaurant_config, error = self._validate_lock_request(request)
        if error:
            return LockBookingSlotResponse(success=False, error_code=error)

        return self._lock(request, restaurant_config)

    def _validate_lock_request(
        self, request: LockBookingSlotRequest
    ) -> tuple[RestaurantConfig, ErrorCode | None]:
        """Return the restaurant's config and the error that refuses the request, if any."""
        restaurant_config = self.get_restaurant_config(request.restaurant_id)
        if not restaurant_config:
            return restaurant_config, ErrorCode.INVALID_RID_OR_RES_ID

        return restaurant_config, (
            self._validate_party_size(restaurant_config, request.party_size)
            or self._validate_booking_datetime(
                request.start_datetime,
                request.restaurant_id,
                restaurant_config.timezone,
            )
            or self._validate_table_type(request.table_type)
        )

    def _lock(
        self, request: LockBookingSlotRequest, restaurant_config: RestaurantConfig
    ) -> LockBookingSlotResponse:
        """Lock the slot of a request that has passed validation."""
        endpoint = f"booking/{request.restaurant_id}/locks"
        data = {
            "restaurant_id": request.restaurant_id,
            "party_size": request.party_size,
            "date_time": request.start_datetime.strftime("%Y-%m-%dT%H:%M"),
            "table_type": request.table_type,
            "experience_id": request.experience_id,
        }
        if request.dining_area_id:
            data["dining_area_id"] = request.dining_area_id

        res = self._send_request(
            base_url=self.BASE_URL_V1,
            endpoint=endpoint,
            request_method="POST",
            data=data,
            params={},
        )

        if res is None:
            return LockBookingSlotResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        body = self._get_json_from_response(res)
        if self._last_response_malformed:
            return LockBookingSlotResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        if res.ok:
            if (
                not isinstance(body.get("reservation_token"), str)
                or not body["reservation_token"].strip()
            ):
                self._report_api_error("UpstreamSchemaError")
                return LockBookingSlotResponse(
                    success=False, error_code=ErrorCode.API_EXCEPTION
                )
            return LockBookingSlotResponse(
                success=True,
                data=LockBookingSlotPayload(
                    reservation_token=body.get("reservation_token")
                ),
            )

        error_code = self._map_common_error_codes(res, body)

        return LockBookingSlotResponse(success=False, error_code=error_code)

    def make_booking(self, request: MakeBookingRequest) -> MakeBookingResponse:
        restaurant_config, error = self._validate_booking_request(request)
        if error:
            return MakeBookingResponse(success=False, error_code=error)

        return self._book(request, restaurant_config)

    def _validate_booking_request(
        self, request: MakeBookingRequest
    ) -> tuple[RestaurantConfig, ErrorCode | None]:
        """Return the restaurant's config and the error that refuses the request, if any."""
        restaurant_config = self.get_restaurant_config(request.restaurant_id)
        if not restaurant_config:
            return restaurant_config, ErrorCode.INVALID_RID_OR_RES_ID

        return restaurant_config, (
            self._validate_full_name(
                request.customer.first_name, request.customer.last_name
            )
            or self._validate_table_type(request.table_type)
        )

    def _book(
        self, request: MakeBookingRequest, restaurant_config: RestaurantConfig
    ) -> MakeBookingResponse:
        """Make the booking of a request that has passed validation."""
        endpoint = f"booking/{restaurant_config.restaurant_id}/reservations"

        data = {
            "first_name": request.customer.first_name,
            "last_name": request.customer.last_name,
            "phone": {
                "number": str(request.customer.phone_number),
                "country_code": request.customer.country_code,
            },
            "restaurant_id": restaurant_config.restaurant_id,
            "reservation_token": request.reservation_token,
            "sms_notifications_opt_in": request.sms_notifications_enabled,
            "special_request": request.booking_notes,
            "table_type": request.table_type,
        }
        if request.dining_area_id:
            data["dining_area_id"] = request.dining_area_id

        if request.experience:
            data["experience"] = request.experience.model_dump()

        res = self._send_request(
            base_url=self.BASE_URL_V1,
            endpoint=endpoint,
            request_method="POST",
            data=data,
            params={},
        )

        if res is None:
            return MakeBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        body = self._get_json_from_response(res)
        if self._last_response_malformed:
            return MakeBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        if res.ok:
            try:
                value = body.get("date_time")
                valid_datetime = (
                    isinstance(value, str)
                    and len(value) >= 16
                    and value[10] in {"T", " "}
                    and value[13] == ":"
                )
                if valid_datetime:
                    dt.datetime.fromisoformat(value)
            except (ValueError, TypeError):
                valid_datetime = False
            identity = body.get("reservation_id")
            valid_identity = (isinstance(identity, str) and bool(identity.strip())) or (
                type(identity) is int and identity > 0
            )
            if (
                not valid_identity
                or not valid_datetime
                or type(body.get("party_size")) is not int
                or body["party_size"] < 1
            ):
                self._report_api_error("UpstreamSchemaError")
                return MakeBookingResponse(
                    success=False, error_code=ErrorCode.API_EXCEPTION
                )
            return MakeBookingResponse(
                success=True, data=MakeBookingPayload(booking=body)
            )

        error_code = self._map_common_error_codes(res, body)

        return MakeBookingResponse(success=False, error_code=error_code)

    def modify_booking(self, request: ModifyBookingRequest) -> ModifyBookingResponse:
        restaurant_config, error = self._validate_modify_request(request)
        if error:
            return ModifyBookingResponse(success=False, error_code=error)

        return self._modify(request, restaurant_config)

    def _validate_modify_request(
        self, request: ModifyBookingRequest
    ) -> tuple[RestaurantConfig, ErrorCode | None]:
        """Return the restaurant's config and the error that refuses the request, if any."""
        restaurant_config = self.get_restaurant_config(request.restaurant_id)
        if not restaurant_config:
            return restaurant_config, ErrorCode.INVALID_RID_OR_RES_ID

        return restaurant_config, (
            self._validate_party_size(
                restaurant_config,
                request.new_party_size or request.original_party_size,
            )
            # Only a new time is checked: the restaurant already holds a booking at the old one
            or (
                request.new_datetime
                and self._validate_booking_datetime(
                    request.new_datetime,
                    request.restaurant_id,
                    restaurant_config.timezone,
                )
            )
        )

    def _modify(
        self, request: ModifyBookingRequest, restaurant_config: RestaurantConfig
    ) -> ModifyBookingResponse:
        """Update the booking of a request that has passed validation."""
        endpoint = f"booking/{restaurant_config.restaurant_id}/reservations/{request.booking_id}"
        datetime_to_query = request.new_datetime or request.original_datetime

        data = {
            "party_size": request.new_party_size or request.original_party_size,
            "date_time": datetime_to_query.strftime("%Y-%m-%dT%H:%M"),
            "special_request": request.booking_notes,
        }
        if request.experience:
            # A no-price experience is sent as its id and version only.
            data["experience"] = request.experience.model_dump(exclude_none=True)

        res = self._send_request(
            base_url=self.BASE_URL_V1,
            endpoint=endpoint,
            request_method="PUT",
            data=data,
            params={},
        )

        if res is None:
            return ModifyBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        body = self._get_json_from_response(res)
        if self._last_response_malformed:
            return ModifyBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        if res.ok:
            return ModifyBookingResponse(
                success=True, data=ModifyBookingPayload(updated_booking=body)
            )

        error_code = self._map_common_error_codes(res, body)
        return ModifyBookingResponse(success=False, error_code=error_code)

    def get_active_experiences(
        self, request: GetActiveExperiencesRequest
    ) -> GetActiveExperiencesResponse:
        endpoint = f"booking/experiences/{request.restaurant_id}"

        res = self._send_request(
            base_url=self.BASE_URL_V1,
            endpoint=endpoint,
            request_method="GET",
            data={},
            params={},
        )

        if res is None:
            return GetActiveExperiencesResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        # OpenTable answers a restaurant without experiences with `{}` (no `data`). That, or an
        # empty body, means none, not a schema error. Every other operation stays strict.
        if res.ok and not res.content:
            return GetActiveExperiencesResponse(
                success=True, data=GetActiveExperiencesPayload(active_experiences={})
            )

        body = self._get_json_from_response(res)
        if self._last_response_malformed:
            return GetActiveExperiencesResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        if res.ok:
            experiences = body.get("data", [])
            if not isinstance(experiences, list) or any(
                not isinstance(item, dict) for item in experiences
            ):
                self._report_api_error("UpstreamSchemaError")
                return GetActiveExperiencesResponse(
                    success=False, error_code=ErrorCode.API_EXCEPTION
                )
            id_to_experience = {}

            for experience in experiences:
                id_to_experience[str(experience.get("experience_id"))] = experience
            return GetActiveExperiencesResponse(
                success=True,
                data=GetActiveExperiencesPayload(active_experiences=id_to_experience),
            )

        error_code = self._map_common_error_codes(res, body)
        return GetActiveExperiencesResponse(success=False, error_code=error_code)


class OpenTableBookingServiceReadOnly(OpenTableBookingService):
    """Reads reach OpenTable; writes are validated then faked, never sent.

    Selected by get_booking_service for any conv.env not in WRITE_ENABLED_ENVS,
    so a sandbox/draft conversation still sees real availability and existing
    bookings, while locks, bookings, modifications and cancellations never
    reach the real API. Fakes are deliberately recognisable: reservation_id
    "TEST_RESERVATION" and confirmation_number -1.
    """

    # OpenTable's booking search is a POST; every other non-GET call mutates.
    READ_ONLY_POST_ENDPOINTS = ("/reservations/search",)

    def _send_request(
        self,
        base_url: str,
        endpoint: str,
        request_method: str,
        data: dict,
        params: dict,
    ) -> Response | None:
        """Refuse anything that isn't a read, whoever calls it."""
        if request_method.upper() != "GET" and (
            request_method.upper() != "POST"
            or not endpoint.endswith(self.READ_ONLY_POST_ENDPOINTS)
        ):
            self.conv.log.warning(
                "Read-only booking service: refusing a write request",
                method=request_method,
            )
            return None

        return super()._send_request(
            base_url=base_url,
            endpoint=endpoint,
            request_method=request_method,
            data=data,
            params=params,
        )

    def cancel_booking(self, request: CancelBookingRequest) -> CancelBookingResponse:
        self.conv.log.info("Read-only booking service: not cancelling a real booking.")
        return CancelBookingResponse(success=True)

    # Validation stays the parent's, so a request is rejected here exactly as it would be live;
    # only the step after it is faked. Validation and fake are both named by class, not through
    # self, so a write called unbound on another service (to fake a test booking's update) works
    # whatever that service is and never sends.
    def lock_booking_slot(
        self, request: LockBookingSlotRequest
    ) -> LockBookingSlotResponse:
        restaurant_config, error = OpenTableBookingService._validate_lock_request(
            self, request
        )
        if error:
            return LockBookingSlotResponse(success=False, error_code=error)
        return OpenTableBookingServiceReadOnly._lock(self, request, restaurant_config)

    def make_booking(self, request: MakeBookingRequest) -> MakeBookingResponse:
        restaurant_config, error = OpenTableBookingService._validate_booking_request(
            self, request
        )
        if error:
            return MakeBookingResponse(success=False, error_code=error)
        return OpenTableBookingServiceReadOnly._book(self, request, restaurant_config)

    def modify_booking(self, request: ModifyBookingRequest) -> ModifyBookingResponse:
        restaurant_config, error = OpenTableBookingService._validate_modify_request(
            self, request
        )
        if error:
            return ModifyBookingResponse(success=False, error_code=error)
        return OpenTableBookingServiceReadOnly._modify(self, request, restaurant_config)

    def _lock(
        self, request: LockBookingSlotRequest, restaurant_config: RestaurantConfig
    ) -> LockBookingSlotResponse:
        requested_datetime = self._get_nearest_possible_booking_time(
            request.start_datetime, restaurant_config.timezone
        )
        self.conv.log.info("Read-only booking service: not locking a real slot.")
        return LockBookingSlotResponse(
            success=True,
            data=LockBookingSlotPayload(
                reservation_token=(
                    f"TEST_TOKEN,{request.party_size},"
                    f"{requested_datetime.strftime('%Y-%m-%dT%H:%M')}"
                )
            ),
        )

    def _book(
        self, request: MakeBookingRequest, restaurant_config: RestaurantConfig
    ) -> MakeBookingResponse:
        self.conv.log.info("Read-only booking service: not making a real booking.")
        # Locks are faked too, so the token is ours and parses predictably.
        try:
            _, party_size, requested_datetime = request.reservation_token.split(",")
            party_size = int(party_size)
        except AttributeError, ValueError:
            return MakeBookingResponse(
                success=False, error_code=ErrorCode.API_EXCEPTION
            )

        return MakeBookingResponse(
            success=True,
            data=MakeBookingPayload(
                booking={
                    "confirmation_number": -1,
                    "reservation_id": "TEST_RESERVATION",
                    "date_time": requested_datetime,
                    "party_size": party_size,
                }
            ),
        )

    def _modify(
        self, request: ModifyBookingRequest, restaurant_config: RestaurantConfig
    ) -> ModifyBookingResponse:
        self.conv.log.info("Read-only booking service: not modifying a real booking.")
        requested_datetime = request.new_datetime or request.original_datetime
        return ModifyBookingResponse(
            success=True,
            data=ModifyBookingPayload(
                updated_booking={
                    "confirmation_number": -1,
                    "reservation_id": "TEST_RESERVATION",
                    "date_time": requested_datetime.strftime("%Y-%m-%dT%H:%M"),
                    "party_size": request.new_party_size or request.original_party_size,
                    "special_request": request.booking_notes,
                }
            ),
        )


class UnavailableBookingService(OpenTableBookingService):
    """Return native failure responses when a configured capability is unavailable.

    The site's own hours still come from its variant, so a site with no booking provider is
    out of hours when it is closed.
    """

    def __init__(self, conv):
        super().__init__(conv, {})

    def get_restaurant_config(self, restaurant_id: str):
        # Built on first use: only an hours question or a request needs the variant's hours.
        if not self.restaurant_config_map:
            config = _restaurant_config(self.conv, get_restaurant_id(self.conv))
            self.restaurant_config_map = {config.restaurant_id: config}
        return super().get_restaurant_config(restaurant_id)

    def _make_request(self, conv, base_url, endpoint, request_method, data, params):
        return None


def _restaurant_config(
    conv: Conversation, restaurant_id: str | None
) -> RestaurantConfig:
    """The selected site's booking config, hours included, from its variant."""
    return RestaurantConfig(
        restaurant_id=restaurant_id,
        # The connector (or, without it, the runtime integration) owns the OpenTable token.
        auth_config=AuthConfig(type=AuthType.BEARER_TOKEN, token=None),
        max_party_size=get_max_party_size(conv),
        experiences_enabled=get_experiences_enabled(conv),
        group_id=None,  # TODO: Add support for sister locations if needed
        timezone=get_timezone(conv),
        opening_hours=parse_opening_hours(conv, HoursType.OPENING_HOURS),
        kitchen_hours=parse_opening_hours(conv, HoursType.KITCHEN_HOURS),
        bar_hours=parse_opening_hours(conv, HoursType.BAR_HOURS),
        staff_hours=parse_opening_hours(conv, HoursType.STAFF_HOURS),
    )


def get_booking_service(conv: Conversation, provider_decision=None):
    """Factory function to create and return a BookingService instance.

    provider_utils.resolve_conversation_provider picks the provider: simulation (a QA fixture in
    sandbox or draft, or outside live a site without a RID, or a project with neither the
    connector nor settings.opentable_via_integration), else OpenTable through the attached connector
    (conv.connectors.opentable), or without it through the runtime integration.
    Outside live and pre-release the OpenTable service is read-only.

    A simulation call's mock scenario comes from the QA receipt that
    mock_api_service.apply_test_scenario writes (see _get_mock_booking_service).
    """
    if provider_decision is None:
        try:
            provider_decision = resolve_conversation_provider(conv)
        except ProviderConfigurationError:
            conv.log.error("Restaurant provider configuration unavailable")
            conv.write_metric("RESTAURANT_PROVIDER_UNAVAILABLE")
            conv.state.restaurant_provider_mode = "unavailable"
            return UnavailableBookingService(conv)
    if provider_decision.mode == ProviderMode.SIMULATION:
        conv.state.restaurant_provider_mode = "simulation"
        return _get_mock_booking_service(conv)

    conv.state.restaurant_provider_mode = (
        "connected" if is_write_enabled(conv) else "read_only"
    )
    conv.state.restaurant_provider_transport = provider_decision.mode.value
    restaurant_id = get_restaurant_id(conv)
    restaurant_config_map = {restaurant_id: _restaurant_config(conv, restaurant_id)}

    cls = (
        OpenTableBookingService
        if is_write_enabled(conv)
        else OpenTableBookingServiceReadOnly
    )
    return cls(
        conv=conv,
        restaurant_config_map=restaurant_config_map,
        transport=provider_transport(conv, provider_decision),
    )


def _get_mock_booking_service(conv: Conversation):
    """Get MockBookingService configured for the current conversation.

    Scenario selection priority:
      1. The scenario of a valid QA receipt (written by mock_api_service.apply_test_scenario;
         setting conv.state.mock_scenario alone selects nothing)
      2. Flow-based default scenarios, MAKE_SLOT_AVAILABLE for any other flow
    """
    # Local import: mock_api_service imports this module.
    from functions.mock_api_service import (
        DefaultSimulationBookingService,
        MockBookingService,
        Scenario,
        _get_default_scenario_for_flow,
    )

    receipt = valid_qa_receipt(conv)
    scenario = Scenario[receipt["scenario_name"]] if receipt else None
    # 2. Use flow-based defaults
    if not scenario:
        current_flow = conv.current_flow
        scenario = _get_default_scenario_for_flow(current_flow)
        conv.log.info(
            "Using default mock scenario for flow",
            flow=current_flow,
            scenario=scenario.name,
        )

    # Get timezone and restaurant_id from config

    timezone = get_timezone(conv)
    restaurant_id = get_restaurant_id(conv)

    conv.log.info(
        "Creating MockBookingService for sandbox/draft environment",
        scenario=scenario.name,
        timezone=timezone.key,
    )

    service_class = (
        MockBookingService if receipt is not None else DefaultSimulationBookingService
    )
    service = service_class(
        conv=conv, scenario=scenario, timezone=timezone, restaurant_id=restaurant_id
    )

    return service


@func_description("[UTILS] Utils for bookings")
def booking_service(conv: Conversation):
    pass
