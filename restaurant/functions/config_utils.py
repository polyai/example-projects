from typing import TYPE_CHECKING

from _gen import *  # <AUTO GENERATED>
from functions.connector_flows import flow_enabled
from functions.provider_utils import (
    ProviderConfigurationError,
    ProviderMode,
    resolve_conversation_provider,
    restaurant_rid,
    valid_qa_receipt,
)
from functions.sms_capability import ready

# Circular import: booking_service.py imports functions from this module, so we
# can't import HoursType at runtime without causing a load-order deadlock.
# TYPE_CHECKING is False at runtime (skips the import) but True for type checkers
# (mypy/pyright), so the "HoursType" string annotation in parse_opening_hours
# resolves correctly during static analysis.
if TYPE_CHECKING:
    from functions.booking_service import HoursType

import datetime as dt
import json
import logging
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# =============================================================================
# DEFAULT VALUES FOR VARIANT ATTRIBUTES
# =============================================================================
# These defaults are used as fallbacks when conv.variant attributes are missing
# or invalid. They prevent call crashes while logging warnings for investigation.
#
# CRITICAL: If any of these defaults are used, a warning is logged. This should
# be investigated as it indicates misconfiguration in site setup or scraping.
# =============================================================================

# Max party size - used for booking validation
DEFAULT_MAX_PARTY_SIZE = 10

# Boolean feature flags - disable features by default when missing to prevent
# crashes in flows that depend on them. This is safer than enabling features
# that may not be properly configured.
DEFAULT_MAKE_BOOKING_ENABLED = False
DEFAULT_AMEND_BOOKING_ENABLED = False
DEFAULT_CANCEL_BOOKING_ENABLED = False
DEFAULT_CSAT_ENABLED = False
DEFAULT_EXPERIENCES_ENABLED = False
DEFAULT_PRIVATE_EVENTS_ENABLED = True
# Needs no integration: a site with no handoff_method gets its parties transferred, not
# collected into a lead it cannot send.
DEFAULT_LARGE_PARTY_SERVICE_TYPE = "restaurant"
DEFAULT_SISTER_SITE_BOOKINGS_ENABLED = False
DEFAULT_V2_AVAILABILITY_ENABLED = False

# Transfer settings
DEFAULT_ALLOW_TRANSFER_OOH = False


def is_sandbox_or_draft(conv) -> bool:
    """Check if running in sandbox or draft environment."""
    return conv.env in ["sandbox", "draft"]


# Allow-list, not deny-list: sandbox, draft, and any env we don't recognise fail safe (no writes).
WRITE_ENABLED_ENVS = frozenset({"live", "pre-release"})


def is_write_enabled(conv) -> bool:
    """True only in an environment cleared to write to the real booking provider."""
    return conv.env in WRITE_ENABLED_ENVS


def is_using_mocks(conv) -> bool:
    """Check if using mock API.

    Only for a sandbox or draft call with a valid QA fixture. Without one, the call uses the
    project's own provider (the connector, or simulation without one).
    """
    if not is_sandbox_or_draft(conv):
        return False
    return valid_qa_receipt(conv) is not None


def opentable_via_integration(conv) -> bool:
    """True when real-time config sets settings.opentable_via_integration to true.

    For a project without the OpenTable connector that reaches OpenTable with its own
    `opentable_api` secret (enterprise clusters).
    """
    settings = (_get_rtc(conv) or {}).get("settings") or {}
    return (
        isinstance(settings, dict) and settings.get("opentable_via_integration") is True
    )


def _parse_time(t: str, context: str) -> dt.time:
    try:
        parts = t.split(":")
        if len(parts) != 2:
            raise ValueError(f"Expected 'HH:MM' format, got '{t}'")
        h, m = map(int, parts)
        return dt.time(h, m)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Invalid time value '{t}' for '{context}'. Expected format 'HH:MM'."
        ) from exc


_SPECIAL_DATE_PREFIX = "special:"


# Opening-hours ranges. The same block is in every template with out-of-hours handling: keep
# the copies identical.
_TIME_RANGE = re.compile(
    r"(\d{1,2}):(\d{2})\s*[-\u2010-\u2015\u2212\u2043\ufe58\ufe63\uff0d]\s*(\d{1,2}):(\d{2})"
)
DAY_MINUTES = 24 * 60


def day_ranges(value) -> list[tuple[int, int]]:
    """One day's hours as (open, close) minutes after midnight, in order: "09:00-12:00;
    13:00-18:00" is [(540, 720), (780, 1080)]. A close at or before the open is past midnight,
    so "22:00-02:00" closes at 2am the next day and "00:00-00:00" (24/7) is open all day;
    "24:00" is midnight. [] for "closed" or anything without a time range."""
    ranges = []
    for h1, m1, h2, m2 in _TIME_RANGE.findall(str(value or "")):
        start, end = int(h1) * 60 + int(m1), int(h2) * 60 + int(m2)
        if int(m1) > 59 or int(m2) > 59 or start >= DAY_MINUTES or end > DAY_MINUTES:
            continue
        ranges.append((start, end if end > start else end + DAY_MINUTES))
    return sorted(ranges)


def open_at_minute(today, yesterday, minute: int) -> bool:
    """Open `minute` minutes after midnight, from today's ranges and yesterday's (which may run
    past midnight into today)."""
    return any(start <= minute < end for start, end in today) or any(
        minute < end - DAY_MINUTES for _start, end in yesterday
    )


_WEEKDAY_NAMES = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
_DAY_GROUPS = {
    "weekdays": range(5),
    "weekends": (5, 6),
    "weekend": (5, 6),
    "daily": range(7),
}
_DAY_LIST = re.compile(r"\s*(?:,|&|/|\band\b)\s*")
_DAY_SPAN = re.compile(
    r"\s*(?:\bto\b|\bthrough\b|\bthru\b|[-\u2010-\u2015\u2212\u2043\ufe58\ufe63\uff0d])\s*"
)
_CLOSED = re.compile(r"\s*(?:closed?)?\s*\.?\s*", re.IGNORECASE)


def _weekday(word: str) -> int | None:
    word = word.strip().rstrip(".").lower()
    if word.endswith("s") and word[:-1] in _WEEKDAY_NAMES:
        word = word[:-1]
    hits = [i for i, name in enumerate(_WEEKDAY_NAMES) if name.startswith(word)]
    return hits[0] if len(word) >= 3 and len(hits) == 1 else None


def line_days(key) -> list[int] | None:
    """The weekdays (Monday is 0) an hours line is for: "Monday" or "Mon" is [0], "Mon-Fri",
    "Monday to Friday" or "Weekdays" is [0..4], "Sat & Sun" is [5, 6] and "Fri-Mon" wraps.
    None when the key isn't a day, a range of days or a list of them."""
    text = str(key or "").strip().lower()
    if text in _DAY_GROUPS:
        return list(_DAY_GROUPS[text])
    days: set[int] = set()
    for part in _DAY_LIST.split(text):
        ends = [_weekday(end) for end in _DAY_SPAN.split(part)]
        if None in ends or len(ends) > 2:
            return None
        first, last = ends[0], ends[-1]
        days.update((first + i) % 7 for i in range((last - first) % 7 + 1))
    return sorted(days) or None


def readable_hours(value) -> bool:
    """A day's value the hours can use: a time range, "closed" or nothing (closed). Anything
    else makes the whole hours text unknown, never a closed day on a guess."""
    return bool(day_ranges(value)) or bool(_CLOSED.fullmatch(str(value or "")))


def _clock(minute: int) -> dt.time:
    """A day_ranges minute as an interval time; a close at or past midnight is that time the
    next day, so it reads as before the open ("09:00-00:00" spans midnight)."""
    minute %= DAY_MINUTES
    return dt.time(minute // 60, minute % 60)


def _parse_hours_string(hours_str: str, context: str) -> list:
    """'12:00-21:00' or '12:00-15:00;17:00-22:00' -> interval dicts, through day_ranges: a
    close at or before the open runs past midnight, 00:00-00:00 is open all day and 24:00 is
    midnight. [] for "closed"; a value with no time range raises, so the hours stay unknown."""
    if hours_str.strip().lower() == "closed":
        return []
    ranges = day_ranges(hours_str)
    if not ranges:
        raise ValueError(
            f"Invalid hours '{hours_str}' for '{context}'. Expected format 'HH:MM-HH:MM'."
        )
    return [{"open": _clock(start), "close": _clock(end)} for start, end in ranges]


def _parse_enterprise_hours(raw: str, context: str) -> dict:
    """Parse the enterprise line-based hours format into interval dicts.

    Format:
        monday: 12:00-23:00
        tuesday: 09:00-15:00;19:00-21:00
        saturday: closed
        special:2025-12-25: closed
        special:12-25: 12:00-16:00

    A line can cover several days ("mon-fri: 12:00-23:00", see line_days). Any line that
    can't be read raises, so the hours stay unknown rather than a day reading closed.
    """
    result = {}
    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(_SPECIAL_DATE_PREFIX):
            colon_idx = line.index(":", len(_SPECIAL_DATE_PREFIX))
            keys = [line[len(_SPECIAL_DATE_PREFIX) : colon_idx].strip()]
        else:
            colon_idx = line.index(":")
            days = line_days(line[:colon_idx])
            if days is None:
                raise ValueError(
                    f"Unknown day '{line[:colon_idx].strip()}' for '{context}'."
                )
            keys = [_WEEKDAY_NAMES[day] for day in days]
        value = line[colon_idx + 1 :].strip()
        for key in keys:
            result[key] = _parse_hours_string(value, f"{context}/{key}")
    return result


def _parse_enterprise_large_party(raw: str) -> dict:
    """Parse the enterprise line-based large party handling format.

    Format:
        max_party_size: 10
        handoff_method: restaurant
        phone_number_type: default
        custom_phone_number: +447777777777
        location_id: 17070
        email_recipient: events@example.com
    """
    flat = {}
    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        key, _, value = line.partition(":")
        if value.strip():
            flat[key.strip()] = value.strip()

    handoff_details = {}
    if "phone_number_type" in flat:
        handoff_details["phone_number_type"] = flat["phone_number_type"]
    if "custom_phone_number" in flat:
        handoff_details["custom_phone_number"] = flat["custom_phone_number"]
    if "location_id" in flat:
        handoff_details["location_id"] = int(flat["location_id"])
    if "email_recipient" in flat:
        handoff_details["email_recipient"] = flat["email_recipient"]

    result = {}
    if "max_party_size" in flat:
        result["max_party_size"] = int(flat["max_party_size"])
    if "handoff_method" in flat:
        result["handoff_method"] = flat["handoff_method"]
    if handoff_details:
        result["handoff_details"] = handoff_details
    return result


def _get_rtc(conv) -> dict | None:
    """Return conv.real_time_config as a dict, or None."""
    try:
        rtc = conv.real_time_config
    except AttributeError:
        return None
    return rtc if isinstance(rtc, dict) else None


def parse_opening_hours(conv: Conversation, hours_type: "HoursType"):
    opening_hours = {}

    opening_hours_raw = conv.variant.get(hours_type.value)

    if opening_hours_raw is None:
        conv.log.warning(
            "Missing hours configuration on variant",
            hours_type=hours_type.value,
        )
        return opening_hours
    if not opening_hours_raw:
        return opening_hours

    if isinstance(opening_hours_raw, str):
        stripped = opening_hours_raw.strip()
        if stripped.startswith("{"):
            try:
                parsed = json.loads(opening_hours_raw)
            except json.JSONDecodeError:
                conv.log.warning(
                    f"Failed to parse {hours_type.value} as JSON",
                    raw_value=opening_hours_raw[:100],
                )
                return opening_hours
            if not isinstance(parsed, dict):
                conv.log.warning(
                    f"{hours_type.value} JSON is not an object",
                    raw_value=opening_hours_raw[:100],
                )
                return opening_hours
            opening_hours_raw = parsed
        else:
            # Read as open all day, but some sites write it to mean closed.
            if any(not any(map(int, times)) for times in _TIME_RANGE.findall(stripped)):
                conv.log.warning(
                    "Hours of 00:00-00:00: write 00:00-24:00 for open all day, or closed",
                    hours_type=hours_type.value,
                )
            try:
                return _parse_enterprise_hours(stripped, hours_type.value)
            except (ValueError, IndexError) as exc:
                conv.log.warning(
                    f"Failed to parse {hours_type.value} as enterprise format",
                    raw_value=opening_hours_raw[:100],
                    error=str(exc),
                )
                return opening_hours

    try:
        regular_hours = opening_hours_raw.get("opening_hours", {})
        special_hours = opening_hours_raw.get("special_dates", {})
        merged_hours = regular_hours | special_hours

        for day_of_week, intervals_raw in merged_hours.items():
            parsed_intervals = []
            for interval in intervals_raw:
                parsed = {
                    "open": _parse_time(interval["open"], hours_type.value),
                    "close": _parse_time(interval["close"], hours_type.value),
                }
                if interval.get("from_previous_day"):
                    parsed["from_previous_day"] = True
                parsed_intervals.append(parsed)
            opening_hours[day_of_week] = parsed_intervals
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        # As in the line format: one bad entry leaves this hours type unconfigured instead
        # of failing every tool that builds the booking service.
        conv.log.warning(
            f"Failed to parse {hours_type.value} as JSON hours",
            raw_value=str(opening_hours_raw)[:100],
            error=str(exc),
        )
        # Fresh dict: never a partly parsed week.
        return {}

    return opening_hours


def _string_to_bool(value: str) -> bool:
    """Convert string representation of boolean to actual bool.

    Converts string "true" (case-insensitive) to True, all other values to False.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return bool(value)


def _flag(conv, name: str, default: bool = False, *, warn: bool = True) -> bool:
    """Feature flag: mock-only state override, then variant attribute, else default."""
    # The state override lets a test call switch a flag; real calls never read it.
    if is_using_mocks(conv) and conv.state.get(name) is not None:
        return _string_to_bool(conv.state.get(name))
    value = conv.variant.get(name)
    if value is not None:
        return _string_to_bool(value)
    if warn:
        conv.log.warning(
            f"No {name} found, using default", **{f"default_{name}": default}
        )
    return default


class SiteTimezoneError(ValueError):
    """The site's timezone attribute is blank or not a tz database name."""


def get_timezone(conv: Conversation) -> ZoneInfo:
    """The site's timezone, from its variant.

    Raises SiteTimezoneError when it is missing or invalid: dates, opening hours, the site's
    country and its currency all depend on it, so none of them is guessed. At the start of a
    call, start_function transfers the caller instead.
    """
    timezone = conv.variant.timezone
    if not timezone or not timezone.strip():
        raise SiteTimezoneError(
            f"Variant '{conv.variant_name}' has no timezone attribute set"
        )
    try:
        return ZoneInfo(timezone.strip())
    # A malformed key (leading or trailing slash) raises ValueError.
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise SiteTimezoneError(
            f"Variant '{conv.variant_name}' has an invalid timezone attribute {timezone!r}: "
            "it must be a tz database name such as Europe/Paris"
        ) from e


def get_current_time(conv: Conversation) -> dt.datetime:
    """
    Get the current time, respecting mock time in test mode.

    Uses mock_current_time from state if set (for testing), otherwise real time.
    Always returns timezone-aware datetime in the restaurant's timezone.
    """
    timezone = get_timezone(conv)
    mock_time = conv.state.get("mock_current_time")
    # Only an ISO string is a mock time; a test double's auto-attribute is not.
    if isinstance(mock_time, str) and mock_time:
        parsed = dt.datetime.fromisoformat(mock_time)
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone)
        return parsed.replace(tzinfo=timezone)
    # Platform clock: real in production, shifted to simulated_at in test runs.
    clock = conv.clock
    try:
        clock_now = clock.now()
    except Exception as e:
        conv.log.warning(
            "Platform clock failed: using the system time",
            error_class=type(e).__name__,
            error=str(e),
        )
        clock_now = None
    if isinstance(clock_now, dt.datetime):
        return clock_now.astimezone(timezone)
    return dt.datetime.now(timezone)


def is_faq_only(conv: Conversation) -> bool:
    """True when no booking provider resolves: a write environment with no restaurant RID.
    Simulation (no RID outside live) is booking-capable."""
    try:
        resolve_conversation_provider(conv)
    except ProviderConfigurationError:
        return True
    return False


# Make booking - bool
def get_make_booking_enabled(conv: Conversation) -> bool:
    """Get make_booking_enabled flag. Returns False with warning if missing."""
    if is_faq_only(conv):
        return False
    return _flag(conv, "make_booking_enabled", DEFAULT_MAKE_BOOKING_ENABLED)


# Experiences - bool (sub-option of make booking)
def get_experiences_enabled(conv: Conversation) -> bool:
    """Get experiences_enabled flag. Returns False with warning if missing."""
    return _flag(conv, "experiences_enabled", DEFAULT_EXPERIENCES_ENABLED)


# Private events - bool
def get_private_events_enabled(conv: Conversation) -> bool:
    """Whether this venue hosts private events (private dining, venue hire). Defaults to on."""
    if is_using_mocks(conv) and conv.state.get("private_events_enabled") is not None:
        return _string_to_bool(conv.state.private_events_enabled)
    value = conv.variant.private_events_enabled
    if value is None or str(value).strip() == "":
        return DEFAULT_PRIVATE_EVENTS_ENABLED
    return _string_to_bool(value)


# Amend booking - bool
def get_amend_booking_enabled(conv: Conversation) -> bool:
    """Get amend_booking_enabled flag. Returns False with warning if missing."""
    if is_faq_only(conv):
        return False
    return _flag(conv, "amend_booking_enabled", DEFAULT_AMEND_BOOKING_ENABLED)


# Cancel booking - bool
def get_cancel_booking_enabled(conv: Conversation) -> bool:
    """Get cancel_booking_enabled flag. Returns False with warning if missing."""
    if is_faq_only(conv):
        return False
    return _flag(conv, "cancel_booking_enabled", DEFAULT_CANCEL_BOOKING_ENABLED)


# N.B. no option to disable confirm booking


# CSAT - bool
def get_csat_enabled(conv: Conversation) -> bool:
    """Get csat_enabled flag. Returns False with warning if missing."""
    return _flag(conv, "csat_enabled", DEFAULT_CSAT_ENABLED)


# SMS enabled - bool
def get_sms_enabled(conv: Conversation) -> bool:
    return ready(conv)


# v2 availability - bool
def get_v2_availability_enabled(conv: Conversation) -> bool:
    """Get v2_availability_enabled flag. Returns False with warning if missing."""
    return _flag(conv, "v2_availability_enabled", DEFAULT_V2_AVAILABILITY_ENABLED)


# =============================================================================
# LARGE PARTY HANDLING — JSON CONFIG PARSER
# =============================================================================
# large_party_handling is a variant attribute containing a stringified JSON
# blob with all large-party configuration. Individual variant attributes
# (large_party_service_type, max_party_size, location_id) are kept as
# backward-compatible fallbacks.
# =============================================================================


def _parse_large_party_handling(conv: Conversation) -> dict | None:
    """Parse large_party_handling from state (mock) or variant.

    Returns the parsed config dict, or None if the attribute is absent or invalid.
    """
    if is_using_mocks(conv):
        state_val = conv.state.get("large_party_handling")
        if state_val is not None:
            if isinstance(state_val, dict):
                return state_val
            if isinstance(state_val, str):
                try:
                    return json.loads(state_val)
                except json.JSONDecodeError:
                    conv.log.warning(
                        "Failed to parse large_party_handling state override as JSON",
                        raw_value=state_val[:200],
                    )
            return None
    variant_value = conv.variant.large_party_handling
    if variant_value is None:
        return None
    if isinstance(variant_value, dict):
        return variant_value
    if isinstance(variant_value, str):
        stripped_value = (
            variant_value.strip()
        )  # strip whitespace before format detection
        if not stripped_value:
            return None
        if stripped_value.startswith("{"):
            try:
                parsed = json.loads(variant_value)
            except json.JSONDecodeError:
                conv.log.warning(
                    "Failed to parse large_party_handling as JSON",
                    raw_value=variant_value[:200],
                )
                return None
            if not isinstance(parsed, dict):
                conv.log.warning(
                    "large_party_handling JSON is not an object",
                    raw_value=variant_value[:200],
                )
                return None
            return parsed
        try:
            return _parse_enterprise_large_party(stripped_value)
        except (ValueError, IndexError) as exc:
            conv.log.warning(
                "Failed to parse large_party_handling as enterprise format",
                raw_value=variant_value[:200],
                error=str(exc),
            )
    return None


# max party size - int
def get_max_party_size(conv: Conversation) -> int:
    # Check state override first (used by test mode to persist between turns)
    # Only check state when using mocks (sandbox/draft) to avoid production overrides
    if is_using_mocks(conv) and conv.state.get("max_party_size") is not None:
        try:
            return int(conv.state.max_party_size)
        except (ValueError, TypeError) as e:
            raise ValueError(
                f"max_party_size state value '{conv.state.max_party_size}' cannot be converted to int: {e}"
            ) from e
    # Prefer large_party_handling JSON
    handling = _parse_large_party_handling(conv)
    if handling is not None and handling.get("max_party_size") is not None:
        try:
            return int(handling["max_party_size"])
        except (ValueError, TypeError) as e:
            conv.log.warning(
                "max_party_size in large_party_handling cannot be converted to int, using fallback",
                value=handling["max_party_size"],
                error=str(e),
            )
    # Backward compat: fall back to individual variant attribute
    if conv.variant.max_party_size is not None:
        try:
            return int(conv.variant.max_party_size)
        except (ValueError, TypeError) as e:
            conv.log.warning(
                "max_party_size value cannot be converted to int, using default",
                default_max_party_size=DEFAULT_MAX_PARTY_SIZE,
                value=conv.variant.max_party_size,
                error=str(e),
            )
            return DEFAULT_MAX_PARTY_SIZE
    else:
        conv.log.warning(
            "No max_party_size found in conv.variant, using default",
            default_max_party_size=DEFAULT_MAX_PARTY_SIZE,
        )
        return DEFAULT_MAX_PARTY_SIZE


# allow transfer OOH - bool
def get_allow_transfer_ooh(conv: Conversation) -> bool:
    """Get allow_transfer_ooh flag. Returns False with warning if missing."""
    return _flag(conv, "allow_transfer_ooh", DEFAULT_ALLOW_TRANSFER_OOH)


# location ID for large party / Tripleseat - int
def get_location_id(conv: Conversation) -> int | None:
    """Get location_id for Tripleseat lead routing. Returns None if not configured."""
    # Prefer large_party_handling JSON (present under handoff_details for Tripleseat)
    handling = _parse_large_party_handling(conv)
    if handling is not None:
        handoff_details = handling.get("handoff_details") or {}
        location_id_raw = handoff_details.get("location_id")
        if location_id_raw is not None:
            try:
                return int(location_id_raw)
            except ValueError, TypeError:
                conv.log.warning(
                    "location_id in large_party_handling cannot be converted to int",
                    value=location_id_raw,
                )
    # Backward compat: fall back to individual variant attribute
    if conv.variant.location_id is not None:
        try:
            return int(conv.variant.location_id)
        except ValueError, TypeError:
            conv.log.warning(
                "location_id value cannot be converted to int",
                value=conv.variant.location_id,
            )
            return None
    return None


# large party service type - string
def get_large_party_service_type(conv: Conversation) -> str:
    """Get service type from large_party_handling JSON, falling back to large_party_service_type.

    Maps handoff_method values from the front-end JSON:
      'tripleseat' → TripleSeatLargePartyService
      'restaurant' → RestaurantHandoffLargePartyService
    """
    # Check state override first (used by test mode to persist between turns)
    if is_using_mocks(conv) and conv.state.get("large_party_service_type") is not None:
        return str(conv.state.large_party_service_type)
    # Prefer large_party_handling JSON
    handling = _parse_large_party_handling(conv)
    if handling is not None:
        handoff_method = handling.get("handoff_method")
        if handoff_method:
            return str(handoff_method).strip().lower()
    # Backward compat: fall back to individual variant attribute
    if conv.variant.large_party_service_type is not None:
        return str(conv.variant.large_party_service_type).strip().lower()
    conv.log.warning(
        "No large party handoff_method configured, using default",
        default_service_type=DEFAULT_LARGE_PARTY_SERVICE_TYPE,
    )
    return DEFAULT_LARGE_PARTY_SERVICE_TYPE


def get_large_party_phone_number_type(conv) -> str:
    """Get phone_number_type from large_party_handling handoff_details.

    Returns 'default' if not configured or if large_party_handling is absent.
    """
    handling = _parse_large_party_handling(conv)
    if handling is not None:
        handoff_details = handling.get("handoff_details") or {}
        phone_number_type = handoff_details.get("phone_number_type")
        if phone_number_type:
            return str(phone_number_type).strip().lower()
    return "default"


def get_large_party_custom_phone_number(conv) -> str | None:
    """Get custom_phone_number from large_party_handling handoff_details.

    Returns None when no custom_phone_number is set or the attribute is absent.
    """
    handling = _parse_large_party_handling(conv)
    if handling is None:
        return None
    handoff_details = handling.get("handoff_details") or {}
    custom_number = handoff_details.get("custom_phone_number")
    return str(custom_number).strip() if custom_number else None


# sister site bookings / cross-selling
def get_sister_site_bookings_enabled(conv: Conversation) -> bool:
    """Get sister_site_bookings_enabled flag. Returns False with warning if missing."""
    return _flag(
        conv, "sister_site_bookings_enabled", DEFAULT_SISTER_SITE_BOOKINGS_ENABLED
    )


def _sister_site_entries(sites: list) -> list:
    """The sites as dicts: one given as a plain name is its variant name. An entry that names no
    variant is left out."""
    entries = [{"variant_name": s.strip()} if isinstance(s, str) else s for s in sites]
    return [e for e in entries if isinstance(e, dict) and e.get("variant_name")]


def get_sister_sites(conv: Conversation) -> list:
    """Get list of sister sites from variant config. Returns [] if missing/invalid."""
    raw = None
    if is_using_mocks(conv) and conv.state.get("sister_sites") is not None:
        raw = conv.state.sister_sites
    if raw is None and conv.variant.sister_sites is not None:
        raw = conv.variant.sister_sites

    if not raw:
        return []

    if isinstance(raw, list):
        return _sister_site_entries(raw)

    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return _sister_site_entries(parsed)
            except json.JSONDecodeError, TypeError:
                conv.log.warning(
                    "Failed to parse sister_sites JSON", raw_value=stripped[:200]
                )
            return []
        return _sister_site_entries(stripped.splitlines())

    return []


_LANGUAGE_CODE = re.compile(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*")


class SiteLanguagesError(ValueError):
    """The site's supported_languages attribute isn't a list of language codes."""


def get_supported_languages(conv: Conversation) -> list:
    """Get supported_languages list from the variant attribute: a JSON array
    ('["en-GB", "da-DK"]'), comma-separated or one code per line.
    Returns [conv.language] if empty or missing; raises SiteLanguagesError for any
    other value that isn't a list of language codes."""
    raw = conv.variant.supported_languages
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        default_lang = conv.language
        conv.log.warning(
            "No supported_languages found in conv.variant, defaulting to project language",
            default_language=default_lang,
        )
        return [default_lang]
    items = raw
    if isinstance(raw, str):
        text = raw.strip()
        try:
            items = (
                json.loads(text) if text.startswith("[") else re.split(r"[,\n]", text)
            )
        except json.JSONDecodeError:
            items = None
    langs = [str(item).strip() for item in items or [] if str(item).strip()]
    if not langs or not all(_LANGUAGE_CODE.fullmatch(lang) for lang in langs):
        raise SiteLanguagesError(
            f"supported_languages of variant {conv.variant_name!r} is not a list of language "
            f"codes: {raw!r}"
        )
    return langs


# restaurant ID
def get_restaurant_id(conv: Conversation) -> str | None:
    """Get restaurant ID (rid).

    With no rid, returns "__unavailable__" when the provider configuration can't be resolved,
    "__simulation__" when the call simulates, and otherwise None with an error log. Callers
    MUST handle None since API calls will fail without this value.
    """
    try:
        rid = restaurant_rid(conv)
    except ProviderConfigurationError:
        rid = None
    if rid:
        return rid
    else:
        try:
            decision = resolve_conversation_provider(conv)
        except ProviderConfigurationError:
            return "__unavailable__"
        if decision.mode == ProviderMode.SIMULATION:
            return "__simulation__"
        conv.log.error(
            "CRITICAL: No rid (restaurant_id) found in conv.variant - API calls will fail",
            attribute="rid",
            variant_name=conv.variant_name,
        )
        return None


# transfer number for a specific handoff destination
def get_transfer_number(conv: Conversation, handoff_to: str) -> str | None:
    transfer_key = f"transfer_number_{handoff_to}"
    value = conv.variant.get(transfer_key)
    # "N/A" is the template's "no number" placeholder, not a dialable destination.
    if not value or str(value).strip().upper() in ("N/A", "NA", "-"):
        return None
    return value.strip() if isinstance(value, str) else value


# disambiguation config
def get_disambiguation(conv: Conversation) -> list:
    """Sites sharing one number, for the disambiguate_site flow. [] when unset.

    Variant attributes arrive as strings, so the JSON list has to be parsed.
    """
    raw = conv.variant.disambiguation
    if isinstance(raw, str):
        if not raw.strip():
            return []
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            conv.log.warning(
                "Failed to parse disambiguation as JSON", raw_value=raw[:200]
            )
            return []
    if not isinstance(raw, list):
        return []
    return [entry for entry in raw if isinstance(entry, dict)]


def get_large_party_email_recipient(conv) -> str | None:
    """Get email_recipient from large_party_handling handoff_details, else the legacy
    large_party_email_recipient attribute."""
    if (
        is_using_mocks(conv)
        and conv.state.get("large_party_email_recipient") is not None
    ):
        return conv.state.large_party_email_recipient
    handling = _parse_large_party_handling(conv)
    if handling is not None:
        handoff_details = handling.get("handoff_details") or {}
        recipient = handoff_details.get("email_recipient")
        if recipient:
            return str(recipient).strip()
    # Backward compat: fall back to individual variant attribute
    legacy = conv.variant.large_party_email_recipient
    if isinstance(legacy, str) and legacy.strip():
        return legacy.strip()
    return None


# =============================================================================
# PICKUP ORDER AND MESSAGE POLICIES (policy_* variant attributes)
# =============================================================================
# Template defaults for the business to confirm in Studio; the onboarding scrape never
# writes policy_*. A blank or unreadable value uses the default.

DEFAULT_ORDER_LEAD_MINUTES = 20
DEFAULT_LARGE_ORDER_LEAD_MINUTES = 45
DEFAULT_LARGE_ORDER_ITEMS = 10
DEFAULT_CATERING_ITEMS = 30
_POLICY_BLANKS = ("", "na", "n/a", "none", "-", "null")


def _policy_text(conv, name: str) -> str:
    value = str(_variant_text(conv, name) or "").strip()
    return "" if value.lower() in _POLICY_BLANKS else value


def _policy_number(conv, name: str, default: int, low: int, high: int) -> int:
    raw = _policy_text(conv, name)
    if not raw:
        return default
    try:
        number = int(float(raw.split()[0]))
    except (ValueError, IndexError):
        conv.log.warning("Unreadable policy, using the default", policy=name, value=raw)
        return default
    if not low <= number <= high:
        conv.log.warning(
            "Policy out of range, using the default", policy=name, value=raw
        )
        return default
    return number


def get_order_lead_minutes(conv) -> int:
    """How long an ordinary pickup order takes (policy_order_lead_minutes, blank: 20)."""
    return _policy_number(
        conv, "policy_order_lead_minutes", DEFAULT_ORDER_LEAD_MINUTES, 5, 240
    )


def get_large_order_items(conv) -> int:
    """How many items make a large order, which takes longer (policy_large_order_items,
    blank: 10)."""
    return _policy_number(
        conv, "policy_large_order_items", DEFAULT_LARGE_ORDER_ITEMS, 2, 200
    )


def get_large_order_lead_minutes(conv) -> int:
    """How long a large order takes (policy_large_order_lead_minutes, blank: 45). Never less
    than an ordinary order."""
    minutes = _policy_number(
        conv,
        "policy_large_order_lead_minutes",
        DEFAULT_LARGE_ORDER_LEAD_MINUTES,
        5,
        480,
    )
    return max(minutes, get_order_lead_minutes(conv))


def get_catering_items(conv) -> int:
    """The most items one phone order takes; more is catering, a message for the manager
    (policy_catering_items, blank: 30). Never fewer than a large order."""
    items = _policy_number(
        conv, "policy_catering_items", DEFAULT_CATERING_ITEMS, 1, 500
    )
    return max(items, get_large_order_items(conv))


# Where 911 is the emergency number (Wikipedia, "List of emergency telephone numbers"): the US,
# its territories and Canada; the other NANP members that use it (not Jamaica, Barbados,
# Trinidad and Tobago or Dominica); Mexico, Central and South America; the Dutch Caribbean;
# the Philippines, Palau, Micronesia and Fiji; Jordan and Liberia.
COUNTRIES_ON_911 = (
    *("US", "CA", "PR", "VI", "GU", "MP", "AS"),
    *(
        "AG",
        "AI",
        "BM",
        "BS",
        "DO",
        "GD",
        "KN",
        "KY",
        "LC",
        "MS",
        "SX",
        "TC",
        "VC",
        "VG",
    ),
    *("MX", "BZ", "CR", "SV", "HN", "PA", "EC", "PY", "UY"),
    *("AW", "BQ", "CW", "PH", "PW", "FM", "FJ", "JO", "LR"),
)


_ZONE_TABLE_WARNED = []


def get_emergency_number(conv) -> str:
    """The number the allergic-reaction line gives (policy_emergency_number).

    Blank: the site's timezone decides, as every copy has its own (the UK and EUW copies get
    Europe/London and Europe/Dublin from sync-config.yaml). 999 in the UK and the Crown
    dependencies, 911 in COUNTRIES_ON_911 (the US, its territories, Canada and the others that
    use it), and 112 anywhere else, including a site whose timezone has no country or whose
    country table can't be read. A missing or invalid timezone raises SiteTimezoneError.
    """
    value = _policy_text(conv, "policy_emergency_number")
    if value and any(c.isdigit() for c in value):
        return value
    # util_functions imports this module, so it is imported here, not at the top.
    from functions.util_functions import site_country

    # A missing or invalid timezone still raises SiteTimezoneError: start_function transfers
    # on it and nothing may be guessed. Anything else (an unreadable tzdata) gives 112.
    try:
        country = site_country(conv)
    except SiteTimezoneError:
        raise
    except Exception:
        country = None
        if not _ZONE_TABLE_WARNED:
            _ZONE_TABLE_WARNED.append(True)
            logging.getLogger(__name__).warning(
                "No readable timezone country table; emergency numbers fall back to 112"
            )
    if country in ("GB", "GG", "JE", "IM"):
        return "999"
    if country in COUNTRIES_ON_911:
        return "911"
    return "112"


def is_web_chat(conv) -> bool:
    """Check if the conversation is over web chat (not voice)."""
    return conv.channel_type in ("webchat.polyai", "chat.polyai")


# Project-specific code calls this.
def get_currency(conv: Conversation) -> str | None:
    """Spoken name of the site's currency (e.g. "pounds"); None if its country has none known."""
    # Imported here: util_functions imports this module.
    from functions.util_functions import CURRENCY_NAMES, get_site_currency

    currency = get_site_currency(conv)
    return CURRENCY_NAMES[currency] if currency else None


@func_description("[UTILS] Utils for accessing agent configurations")
def config_utils(conv: Conversation):
    pass


def _offer_by_text_actions(conv: Conversation, sms_id: str) -> str:
    """Topic actions for information that can also be sent as a text, when this call can send it."""
    if ready(conv, sms_id):
        # Plain name on purpose: {{fn:}} isn't resolved inside $var topic actions.
        return f'Offer the information verbally, then ask the user if they\'d like this in a text message. If yes, call start_sms with sms_id="{sms_id}", number_confirmed=false and the phone number to text (or "-" to use the caller number).'
    return "Provide the information directly. Do not offer to send text messages."


def get_email_topic_actions(conv: Conversation) -> str:
    """Returns the appropriate actions string for email topic based on SMS enabled status."""
    return _offer_by_text_actions(conv, "email")


def _variant_text(conv: Conversation, name: str) -> str:
    return str(conv.variant.get(name) or "").strip()


def get_address_line(conv: Conversation) -> str:
    """The configured address as a fact, or how to answer when it isn't configured."""
    address = _variant_text(conv, "address")
    if address:
        return f"Address: {address}."
    return (
        "Address: not listed. Give it only if it's in your knowledge base for this restaurant; otherwise say you "
        "don't have the address to hand."
    )


def get_phone_line(conv: Conversation) -> str:
    """The configured public phone number as a fact, or how to answer when it isn't configured."""
    phone = _variant_text(conv, "phone_number")
    if phone:
        return f"Phone number: {phone}. Read it digit by digit."
    return (
        "Phone number: not listed. Give it only if it's in your knowledge base for this restaurant; otherwise say "
        "you don't have the number to hand. Never "
        "give a transfer or booking-system number as the restaurant's number."
    )


def get_take_out_line(conv: Conversation) -> str:
    """The take_out topic's content: pickup orders today while take_order is switched on,
    otherwise that no orders are taken by phone."""
    if flow_enabled(conv, "take_order"):
        return "Phone orders on this line are for pickup today. We don't take card details over the phone."
    return "We don't take food orders over the phone on this line."


def get_message_line(conv: Conversation) -> str:
    """The message_for_manager topic's content: that messages are read while take_message is
    switched on, otherwise what start_message does instead."""
    if flow_enabled(conv, "take_message"):
        return "The manager reads messages left on this line."
    # Plain name on purpose: {{fn:}} isn't resolved inside $var topic content.
    return (
        "Messages for the manager aren't taken on this line, so never offer to take one. "
        "If they want to leave one, call start_message and say only what it returns: don't "
        "promise to put them through before it does."
    )


def get_address_topic_actions(conv: Conversation) -> str:
    """Returns the appropriate actions string for address topic based on SMS enabled status."""
    return _offer_by_text_actions(conv, "address")


MENU_GUIDANCE = (
    "Answer only from what you know about this restaurant's menu; if you don't have the detail, "
    "say so. Never list or price a dish you don't know about, and never offer a discount or "
    "anything free. During a pickup order, never give a price for it: the total is confirmed at "
    "pickup."
)


def get_menu_topic_actions(conv: Conversation) -> str:
    """Returns the appropriate actions string for menu topic based on SMS enabled status."""
    sms_enabled = ready(conv, "menu")
    if sms_enabled:
        # Plain name on purpose: {{fn:}} isn't resolved inside $var topic actions.
        return f'{MENU_GUIDANCE} Ask the user if they\'d like a text message with a link to the menu. If yes, call start_sms with sms_id="menu", number_confirmed=false and the phone number to text (or "-" to use the caller number).'
    else:
        return f"{MENU_GUIDANCE} Do not offer to send text messages."
