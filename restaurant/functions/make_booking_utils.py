import ast
import datetime as dt
from copy import deepcopy
from typing import Any

from _gen import *  # <AUTO GENERATED>

# check_availability function is imported lazily inside functions that need it to avoid circular import
from functions.booking_service import (
    Availability,
    ErrorCode,
    HoursType,
    LockBookingSlotRequest,
    get_booking_service,
    nearest_possible_booking_time,
)
from functions.config_utils import (
    get_current_time,
    get_max_party_size,
    get_restaurant_id,
    get_sms_enabled,
    is_write_enabled,
)
from functions.result_helpers import (
    create_error_result,
    create_normal_result,
    create_transfer_result,
    is_deflected_handoff,
)
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import (
    DEFAULT_CURRENCY_DENOMINATOR,
    PAYMENT_POLICIES,
    get_site_currency,
    is_na,
    spoken_amount,
    spoken_policy_amount,
    spoken_table_type,
    table_type_value,
    valid_table_types,
)

# Slot keys in dining_area_to_table_types that represent a plain (non-experience)
# booking. The parser emits "standard"; "default" is accepted as a legacy alias
# used by some mocks/tests. Table types nested under any other key are only
# bookable AS that experience, so a standard booking must never match them
# (AKT20-240).
NON_EXPERIENCE_SLOT_KEYS = ("standard", "default")


def _matches_slot_key(slot_key, experience_id) -> bool:
    """Whether a dining-area slot key matches the requested booking type.

    A standard booking (falsy ``experience_id``) matches only the non-experience
    keys; an experience booking matches only its own experience id. This stops a
    standard booking from falsely matching an experience's seating on an
    experience-only slot, whose lock would return NO_AVAILABILITY / HTTP 404
    (AKT20-240).
    """
    try:
        if experience_id:
            return (
                slot_key not in NON_EXPERIENCE_SLOT_KEYS
                and int(slot_key) == experience_id
            )
        return slot_key in NON_EXPERIENCE_SLOT_KEYS
    except ValueError, TypeError:
        return False


# Table type to book in a dining area when the caller didn't ask for one and the
# area has no standard tables (e.g. a bar-top area that only has bar seats).
_AREA_TABLE_TYPE_PREFERENCE = ["default", "highTop", "counter", "outdoor", "bar"]


def dining_area_label(avail, area_id: str) -> str | None:
    """The name to say for a dining area, or None when there's no sayable one.

    OpenTable's ids are numbers, so without a name from availability-metadata the
    area is left out rather than read out as a number. OpenTable's catch-all
    "Other" area isn't one a caller can ask for either.
    """
    name = (getattr(avail, "dining_area_names", None) or {}).get(area_id)
    if not name:
        if area_id.isdigit():
            return None
        # Mock ids are words (e.g. "garden_terrace" -> "Garden Terrace").
        name = (
            "main dining room"
            if area_id == "main"
            else area_id.replace("_", " ").title()
        )
    if _canonical_area_name(name) == "other":
        return None
    return name


# Words callers add around an area's name ("the lounge", "patio area").
_AREA_FILLER_WORDS = {"the", "our", "your", "area", "section"}


def _canonical_area_name(name: str) -> str:
    words = "".join(ch if ch.isalnum() else " " for ch in name.lower()).split()
    return "".join(w for w in words if w not in _AREA_FILLER_WORDS) or "".join(words)


def _all_availabilities(availability_data) -> list:
    if not availability_data:
        return []
    avails = (
        [availability_data.exact_availability]
        if availability_data.exact_availability
        else []
    )
    for group in (
        availability_data.closest_availabilities,
        availability_data.other_availabilities,
    ):
        for availabilities in group.values():
            avails.extend(availabilities)
    return avails


def _areas_at(avail, experience_id) -> dict[str, tuple[str, set[str]]]:
    """Sayable dining areas in one availability: area id -> (name, table types)."""
    areas = {}
    if not avail:
        return areas
    for area_id, by_experience in avail.dining_area_to_table_types.items():
        label = dining_area_label(avail, area_id)
        if not label:
            continue
        table_types = set()
        for exp_id, types in by_experience.items():
            if _matches_slot_key(exp_id, experience_id):
                table_types.update(types)
        if table_types:
            areas[area_id] = (label, table_types)
    return areas


def _area_times(
    conv: Conversation,
    availability_data,
    area_key: str,
    experience_id,
    table_type,
    exclude: str,
    requested_datetime_str,
) -> list:
    """The times (in order) with a table in the area, other than the chosen slot `exclude`."""
    if not availability_data:
        return []
    slots = [(requested_datetime_str, [availability_data.exact_availability])]
    for group in (
        availability_data.closest_availabilities,
        availability_data.other_availabilities,
    ):
        slots.extend(
            (t.strftime("%Y-%m-%dT%H:%M"), avails) for t, avails in group.items()
        )
    times = set()
    for time_str, availabilities in slots:
        if not time_str or time_str == exclude:
            continue
        for avail in availabilities:
            for label, area_types in _areas_at(avail, experience_id).values():
                types = area_types & _allowed_table_types(conv)
                if _canonical_area_name(label) == area_key and (
                    types if not table_type else table_type in types
                ):
                    times.add(time_str)
    chosen = dt.datetime.fromisoformat(exclude)
    return [
        _alternative_time(dt.datetime.fromisoformat(t), chosen) for t in sorted(times)
    ]


def _allowed_table_types(conv: Conversation) -> set[str]:
    """Table types a booking can be made for, in the internal names ("default", ...)."""
    return set(valid_table_types)


def _known_areas(availability_data, experience_id) -> dict[str, str]:
    """Canonical name -> name of every area with a table for this party around this time.

    Tells an area that's full at one time apart from one the restaurant doesn't have.
    """
    known = {}
    for avail in _all_availabilities(availability_data):
        for label, _types in _areas_at(avail, experience_id).values():
            known.setdefault(_canonical_area_name(label), label)
    return known


def _restaurant_area_keys(conv: Conversation) -> set[str]:
    """Canonical names of every area OpenTable lists for this restaurant, open or not."""
    cache = conv.state.get("dining_area_names_cache")
    names = cache.get(str(get_restaurant_id(conv))) if isinstance(cache, dict) else None
    if not isinstance(names, dict):
        return set()
    keys = {
        _canonical_area_name(name) for name in names.values() if isinstance(name, str)
    }
    return keys - {"other"}


def _area_names_missing(availability_data) -> bool:
    """True when OpenTable's area-name lookup failed: areas have ids but none has a name.

    One unnamed area alone (e.g. one OpenTable marks inactive, which the lookup skips)
    doesn't mean the lookup failed.
    """
    has_unnamed_id = False
    for avail in _all_availabilities(availability_data):
        if getattr(avail, "dining_area_names", None):
            return False
        has_unnamed_id = has_unnamed_id or any(
            a.isdigit() for a in avail.dining_area_to_table_types
        )
    return has_unnamed_id


def clear_dining_area(conv: Conversation) -> None:
    for key in ("dining_area_id", "dining_area_name", "dining_area_key"):
        conv.state.pop(key, None)


def requested_area_key(conv: Conversation, requested_area) -> str | None:
    """What identifies the dining area a caller asked for, or None when they asked for none."""
    if (
        not requested_area
        or is_na(conv, requested_area)
        or str(requested_area).strip() == "-"
    ):
        return None
    return _canonical_area_name(str(requested_area))


def _remember_declined_area(conv: Conversation, area_key: str) -> None:
    """Areas already explained to the caller as unavailable, so finalizing doesn't ask again."""
    declined = list(conv.state.get("dining_areas_declined") or [])
    if area_key not in declined:
        declined.append(area_key)
    conv.state.dining_areas_declined = declined


def apply_late_dining_area(
    conv: Conversation, requested_area: str
) -> tuple[str, bool] | None:
    """Book the dining area a caller asked for after their slot was already held.

    Re-holds the same slot in that area. Returns None to carry on finalizing, or
    (message, back_to_availability) with conv.state left as it was when the area
    can't be held: back_to_availability is True when it has no table at that time
    (the caller picks again in Handle availability), False when OpenTable failed
    otherwise (the held slot stays, and the area is only a note).
    """
    area_key = requested_area_key(conv, requested_area)
    if area_key is None:
        return None
    current = conv.state.get("dining_area_name")
    if current and _canonical_area_name(current) == area_key:
        return None
    # Already told this area isn't available (or doesn't exist): it stays a note.
    if area_key in (conv.state.get("dining_areas_declined") or []):
        return None

    datetime_str = conv.state.get("datetime_str")
    availability_data = conv.state.get("availability_data")
    if not datetime_str or not availability_data:
        return None
    experience_id = (conv.state.get("selected_experience") or {}).get("experience_id")
    # A real area with no table around this time goes on to select_dining_area, so
    # the caller is told.
    known_areas = _known_areas(availability_data, experience_id)
    if area_key not in known_areas and area_key not in _restaurant_area_keys(conv):
        # Matches none of the restaurant's area names: say which there are, once, so
        # "the bar" can become "Bar Top". Without names (lookup failed) it's a note.
        if not known_areas or _area_names_missing(availability_data):
            return None
        conv.write_metric("DINING_AREA_NOT_FOUND", requested_area)
        _remember_declined_area(conv, area_key)
        names = ", ".join(sorted(known_areas.values()))
        return (
            f"There is no dining area called '{requested_area}'. The dining areas with tables "
            f"around this time are: {names}. If the caller meant one of these, call "
            "handle_finalize_booking again with its name as selected_dining_area. If not (e.g. "
            "a seat by the window), call it again with selected_dining_area '-' and keep their "
            "preference in booking_notes.",
            False,
        )
    # The caller's own table type: the held one may have been picked for an area.
    table_type = conv.state.get("caller_table_type") or "default"
    previous_id, previous_name = conv.state.get("dining_area_id"), current
    previous_key = conv.state.get("dining_area_key")

    def restore():
        clear_dining_area(conv)
        if previous_id:
            conv.state.dining_area_id = previous_id
        if previous_name:
            conv.state.dining_area_name = previous_name
        if previous_key:
            conv.state.dining_area_key = previous_key

    book_type, message = select_dining_area(
        conv,
        availability_data,
        datetime_str,
        requested_area,
        table_type,
        experience_id,
        conv.state.get("requested_datetime"),
    )
    if message:
        restore()
        return message, True

    response = get_booking_service(conv).lock_booking_slot(
        LockBookingSlotRequest(
            restaurant_id=get_restaurant_id(conv),
            party_size=int(conv.state.party_size),
            start_datetime=dt.datetime.fromisoformat(datetime_str),
            table_type=book_type,
            experience_id=int(experience_id) if experience_id else None,
            dining_area_id=int(area_id)
            if (area_id := conv.state.get("dining_area_id"))
            else None,
        )
    )
    if not response.success or not (response.data and response.data.reservation_token):
        conv.log.warning(
            "Could not hold the slot in the requested dining area",
            error_code=response.error_code.value if response.error_code else None,
        )
        area_name = conv.state.dining_area_name
        _remember_declined_area(conv, area_key)
        restore()
        time_display = datetime_str.split("T")[-1]
        if response.error_code == ErrorCode.NO_AVAILABILITY:
            return (
                f"**IMPORTANT: The {area_name} has no table for this party at {time_display}.** You MUST say so. "
                f"Let the caller choose another time or area, or {time_display} with no area (their "
                "preference goes in the booking notes as a request, not a guarantee). Then call "
                "handle_select_booking_slot with their choice (selected_dining_area '-' for no area). "
                "Their name and phone number are already collected: once the new slot is held, call "
                "handle_finalize_booking again without asking for them.",
                True,
            )
        return (
            f"The {area_name} couldn't be secured just now. Tell the caller you can't guarantee the "
            f"{area_name}, but you'll add it to the booking notes as a request, and ask if they'd like to "
            "go ahead. If they do, call handle_finalize_booking again with that request in booking_notes.",
            False,
        )

    conv.state.res_token = response.data.reservation_token
    conv.state.table_type = book_type
    remember_held_slot(conv)
    return None


def select_dining_area(
    conv: Conversation,
    availability_data,
    datetime_str: str,
    requested_area: str,
    table_type: str,
    experience_id,
    requested_datetime_str,
):
    """Pick the OpenTable dining area for the slot the caller chose.

    Returns (table_type_to_book, None) once conv.state.dining_area_id/name are set
    (or cleared, when no area was asked for), or (None, message) when the area
    can't be booked at that time. The message tells the model what to offer.
    table_type is the caller's table type ("default" when they didn't ask for one).
    """
    clear_dining_area(conv)
    area_key = requested_area_key(conv, requested_area)
    if area_key is None:
        return table_type, None

    time_display = datetime_str.split("T")[-1]
    specific_type = table_type if table_type and table_type != "default" else None
    # The area decides where they sit: a patio request often also comes through as
    # "outdoor", and the patio's own tables may be listed as standard.
    if specific_type == "outdoor":
        specific_type = None

    known_areas = _known_areas(availability_data, experience_id)

    if area_key not in known_areas and _area_names_missing(availability_data):
        # OpenTable's area names didn't arrive in time: the area may well exist.
        conv.write_metric("DINING_AREA_NOT_FOUND", "names_unavailable")
        return None, (
            "The restaurant's dining areas can't be checked just now, so this can't be booked as an "
            "area. Call handle_select_booking_slot again with selected_dining_area '-', and add their "
            "seating preference to the booking notes: tell them it's a request the team will try to "
            "accommodate, not a guarantee."
        )

    if area_key not in known_areas:
        conv.write_metric("DINING_AREA_NOT_FOUND", requested_area)
        _remember_declined_area(conv, area_key)
        names = ", ".join(sorted(known_areas.values()))
        return None, (
            f"There is no dining area called '{requested_area}' with a table for this party around this time. "
            + (
                f"The dining areas with tables are: {names}. If the caller meant one of these, call "
                "handle_select_booking_slot again with its name as selected_dining_area. "
                if names
                else ""
            )
            + "Otherwise call handle_select_booking_slot again with selected_dining_area '-', and add "
            "their seating preference to the booking notes: tell them it's a request the team will "
            "try to accommodate, not a guarantee."
        )

    area_name = known_areas[area_key]
    areas_now: dict[str, tuple[str, set[str]]] = {}
    for avail in _availabilities_at_time(
        availability_data, datetime_str, requested_datetime_str
    ):
        for area_id, (label, types) in _areas_at(avail, experience_id).items():
            areas_now[area_id] = (
                label,
                areas_now.get(area_id, (label, set()))[1] | types,
            )

    for area_id, (label, area_types) in areas_now.items():
        types = area_types & _allowed_table_types(conv)
        if _canonical_area_name(label) != area_key or not types:
            continue
        if specific_type:
            if specific_type not in types:
                continue
            book_type = specific_type
        else:
            book_type = next(
                (t for t in _AREA_TABLE_TYPE_PREFERENCE if t in types), sorted(types)[0]
            )
        # Only OpenTable's own (numeric) ids go to the API; mock areas have word ids.
        if area_id.isdigit():
            conv.state.dining_area_id = area_id
        conv.state.dining_area_name = label
        conv.state.dining_area_key = area_key
        conv.write_metric("DINING_AREA_SELECTED", label)
        return book_type, None

    conv.write_metric("DINING_AREA_UNAVAILABLE", area_name)
    _remember_declined_area(conv, area_key)
    other_areas_now = sorted(
        {
            label
            for label, types in areas_now.values()
            if _canonical_area_name(label) != area_key
            and (types & _allowed_table_types(conv))
            and (not specific_type or specific_type in types)
        }
    )
    area_times = _area_times(
        conv,
        availability_data,
        area_key,
        experience_id,
        specific_type,
        datetime_str,
        requested_datetime_str,
    )
    return None, (
        f"**IMPORTANT: The {area_name} has no table for this party at {time_display}.** You MUST say so "
        "before offering anything else. "
        + (
            f"The {area_name} has tables at: {', '.join(area_times)}. "
            if area_times
            else f"The {area_name} has no other tables for this party around this time. "
        )
        + (
            f"At {time_display} there are tables in: {', '.join(other_areas_now)}. "
            if other_areas_now
            else ""
        )
        + f"Let the caller choose the {area_name} at another time, another area at {time_display}, or "
        f"{time_display} with no area (their preference goes in the booking notes as a request, not a "
        "guarantee). Then call handle_select_booking_slot with their choice (selected_dining_area '-' for no area)."
    )


@func_description(
    "NOT TO BE CALLED DIRECTLY. Helpers for checking availability and locking a booking slot"
)
def make_booking_utils(conv: Conversation):
    # Add your function definition here.
    # You can optionally return a string that will be fed back to the LLM.
    pass


def parse_experience_ids(
    conv: Conversation, selected_experience_ids: Any
) -> tuple[set[int], str | None]:
    """
    Parse and validate experience IDs from string representation.

    LLM functions can only pass primitive types, so experience ID lists
    are serialized as strings like "[123, 456]" or "N/A" for standard bookings.

    Args:
        conv: Conversation object (used to validate against active_experiences)
        selected_experience_ids: String representation of experience IDs list

    Returns:
        Tuple of (experience_ids_set, error_message)
        - On success: (set of experience IDs, None)
        - On failure: (empty set, error message string)

    Examples:
        >>> parse_experience_ids(conv, "[123, 456]")
        ({123, 456}, None)
        >>> parse_experience_ids(conv, "N/A")
        (set(), None)
        >>> parse_experience_ids(conv, "[]")
        (set(), None)
        >>> parse_experience_ids(conv, "[invalid]")
        (set(), "selected_experience_ids is not a valid list.")
    """
    # Handle already-parsed values (defensive) - check BEFORE is_na to avoid type errors
    if isinstance(selected_experience_ids, set):
        return selected_experience_ids, None
    if isinstance(selected_experience_ids, list):
        return set(selected_experience_ids) if selected_experience_ids else set(), None

    # Handle N/A, empty, or missing values (only for string/None types)
    if is_na(conv, selected_experience_ids):
        return set(), None

    # Handle non-string types - only int is valid as a single value
    if not isinstance(selected_experience_ids, str):
        if isinstance(selected_experience_ids, int):
            # Single integer value (defensive - LLM should pass as string)
            return {selected_experience_ids}, None
        # Unexpected type (dict, tuple, etc.)
        return (
            set(),
            f"selected_experience_ids has unexpected type: {type(selected_experience_ids).__name__}",
        )

    # Parse string representation
    try:
        parsed = (
            ast.literal_eval(selected_experience_ids) if selected_experience_ids else []
        )

        # If the result is a single integer, wrap it into a list
        if isinstance(parsed, int):
            parsed = [parsed]

        # Validate that result is a list
        if not isinstance(parsed, list):
            return set(), "selected_experience_ids must be a list."

        # Validate that all items are integers
        if not all(isinstance(x, int) for x in parsed):
            return set(), "selected_experience_ids contains some non-integer values"

        # Validate that all experience IDs match active experiences
        active_experiences = conv.state.get("active_experiences") or {}
        for experience_id in parsed:
            if experience_id not in active_experiences:
                return (
                    set(),
                    f"{experience_id} in selected_experience_ids does not match any active experiences",
                )

        return set(parsed), None

    except ValueError, SyntaxError:
        return set(), "selected_experience_ids is not a valid list."


def handle_restaurant_closed(conv: Conversation, date_str: str, time_str: str):
    """Check if the restaurant is closed on a special date or regular opening hours."""

    booking_service = get_booking_service(conv)

    requested_datetime, datetime_parse_error = parse_date_time(date_str, time_str)

    if datetime_parse_error:
        return datetime_parse_error["message"]

    restaurant_id = get_restaurant_id(conv)

    opening_hours = booking_service.get_opening_intervals(
        restaurant_id,
        requested_datetime,
        HoursType.OPENING_HOURS,
        llm_friendly_format=True,
    )

    # A day with no hours listed (None) is unknown, not closed: availability decides, as the
    # hours answer says the hours aren't listed.
    if not booking_service.is_restaurant_closed(restaurant_id, requested_datetime):
        return None

    # Closed for the day itself; the night before can still run into its early hours.
    closed_all_day = opening_hours == "Closed"
    next_day = requested_datetime + dt.timedelta(days=1)
    if not closed_all_day and booking_service.open_from_night_before(
        restaurant_id, next_day
    ):
        return f"The requested time is outside operating hours. The restaurant is open {opening_hours} that day, and {time_str} that night is on {next_day.strftime('%Y-%m-%d')}. If that's the night the caller means, check availability for that date instead. Otherwise tell the caller the hours and ask what time within them suits. Don't call any time free until you've checked it."

    booking_type = "AMEND" if conv.state.get("cca_intent") == "modify" else "CREATE"
    conv.write_metric(f"{booking_type}_BOOKING_RESTAURANT_CLOSED", write_once=True)
    if closed_all_day:
        return f"The restaurant is closed on {date_str}. Clearly state that the restaurant is closed and cannot accept bookings for that date. Ask if they would like to book for a different day instead."
    return f"The requested time is outside operating hours. The restaurant is open {opening_hours} that day. Tell the caller the hours and ask what time within them suits. Don't call any time free until you've checked it."


def get_nearest_possible_booking_time(conv, input_dt):
    """Get the nearest possible booking time (at least 15 minutes from now)."""
    return nearest_possible_booking_time(
        input_dt, get_current_time(conv).replace(tzinfo=None)
    )


def get_availability_at_time(
    availability_data,
    datetime_str: str,
    table_type: str | None = None,
    experience_id: int | None = None,
    requested_datetime_str: str | None = None,
):
    """Get availability information for a specific time from structured availability data.

    Args:
        availability_data: The CheckAvailabilityPayload from booking_service
        datetime_str: The datetime string to check (format: YYYY-MM-DDTHH:MM)
        table_type: Optional table type filter
        experience_id: Optional experience ID filter
        requested_datetime_str: The originally requested datetime string (for exact_availability matching)
    """
    for avail in _availabilities_at_time(
        availability_data, datetime_str, requested_datetime_str
    ):
        if not (table_type or experience_id):
            return avail
        for area_dict in avail.dining_area_to_table_types.values():
            for slot_key, table_types in area_dict.items():
                table_match = not table_type or table_type in table_types
                if _matches_slot_key(slot_key, experience_id) and table_match:
                    return avail
    return None


def _availabilities_at_time(
    availability_data, datetime_str: str, requested_datetime_str=None
):
    """Every availability entry at a time, from the same sources get_availability_at_time reads.

    booking_service keeps one entry per availability type and dining area, so a single time can
    hold several (e.g. an experience in one area and bar seating in another).
    """
    if not availability_data:
        return []
    entries = []
    if (
        availability_data.exact_availability
        and requested_datetime_str
        and datetime_str == requested_datetime_str
    ):
        entries.append(availability_data.exact_availability)
    for slots in (
        availability_data.closest_availabilities,
        availability_data.other_availabilities,
    ):
        for time_dt, availabilities in slots.items():
            if time_dt.strftime("%Y-%m-%dT%H:%M") == datetime_str:
                entries.extend(availabilities)
    return entries


def availability_data_for_slot(
    conv,
    availability_data,
    date,
    time,
    party_size,
    datetime_str,
    table_type,
    experience_ids,
):
    """(availability data with an entry at datetime_str, the re-check's result or None).

    The saved results are for the last date, time and party size checked. A caller who goes back
    to another day or time can pick a slot they don't include, whose payment terms then came out
    as nothing to pay, so that slot is checked again. A check that stops early (closed, outside
    hours, API error) saves nothing: the data is then None and the check's result is the answer.

    A party that grew after the check was held at a time free only for the smaller party, which
    the booking API then refused. Nothing is held for another party size: the agent checks the
    new size first, which also starts the sister-site search for it afresh.
    """
    # Results saved before their party size was recorded with them count as this party's.
    checked_party_size = conv.state.get("availability_party_size")
    if checked_party_size not in (None, int(party_size)):
        return None, party_size_not_checked_result(
            date, time, checked_party_size, party_size
        )
    if _availabilities_at_time(
        availability_data, datetime_str, conv.state.get("requested_datetime")
    ):
        return availability_data, None
    # Imported here: check_availability imports this module (circular import).
    from functions.check_availability import _check_availability

    # Cleared first, so results without this slot are never read back after such a check.
    conv.state.pop("availability_data", None)
    result = _check_availability(
        conv, date, time, party_size, table_type, experience_ids, keep_site=True
    )
    if conv.state.get("cross_sell_offered_site"):
        # Nothing here, so the times saved are a sister site's: the caller hears about it first.
        return None, result
    return conv.state.get("availability_data"), result


def slot_not_held_result(date: str, time: str):
    """What to do when a slot can't be held from the availability checked last."""
    return create_error_result(
        f"No table is held yet, so the booking is NOT made: {time} on {date} has to be checked "
        "again before it can be held. Don't ask for their name yet. Call "
        "handle_check_availability for that time and help them choose from what is free."
    )


def party_size_not_checked_result(date: str, time: str, checked_party_size, party_size):
    """What to do when a slot is picked for another party size than the one checked."""
    return create_error_result(
        f"No table is held yet, so the booking is NOT made: availability was checked for a party "
        f"of {checked_party_size}, not {party_size}. Don't ask for their name yet. Call "
        f"handle_check_availability for {time} on {date} for {party_size} and help them choose "
        "from what is free."
    )


def get_cancellation_policy_from_availability(
    availability: Availability | None, experience_id: int | None = None
) -> str | None:
    """Extract cancellation policy type from an Availability object.

    Returns None if no cancellation policy exists or if policy type is "None".
    Returns the policy type string (e.g., "Deposit", "Hold", "Prepayment") otherwise.
    """
    if not availability:
        return None

    policy_type = None

    # For experiences, check experience-specific policies
    if experience_id and str(experience_id) in availability.cancellation_policies:
        policy_type = availability.cancellation_policies[str(experience_id)].type
    # For standard bookings, check default policy
    elif "default" in availability.cancellation_policies:
        policy_type = availability.cancellation_policies["default"].type
    # Check if any policy exists
    elif availability.cancellation_policies:
        # Return first policy type found
        policies = list(availability.cancellation_policies.values())
        policy_type = policies[0].type if policies else None

    # Filter out the string "None" - return Python None instead
    # This ensures proper falsy behavior when checking for cancellation policies
    if policy_type == "None" or policy_type is None:
        return None

    return policy_type


def _format_table_types_for_display(table_types: set) -> str:
    """Format table types as a caller hears them ("default" is "standard", "highTop" "high-top")."""
    return ", ".join(spoken_table_type(t) for t in sorted(table_types))


def _alternative_time(slot: dt.datetime, requested: dt.datetime) -> str:
    """A free time, with its date when that isn't the date asked for: a search around midnight
    also finds times on the date before or after."""
    return slot.strftime(
        "%H:%M" if slot.date() == requested.date() else "%H:%M on %A %d %B"
    )


def format_availability_for_llm(
    availability_data,
    requested_datetime: dt.datetime,
    conv: Conversation | None = None,
    standard_only: bool = False,
) -> str:
    """Format structured availability data into a natural, LLM-readable format.

    Handles 5 scenarios:
    1. Standard AND experiences at exact time
    2. Standard at exact time, experiences at alternatives
    3. Only experiences at exact time, standard at alternatives
    4. Only standard available, no experiences
    5. Only experiences available, no standard

    standard_only leaves out the experiences the last check found.
    """
    if not availability_data:
        return "No availability found for the requested date."

    # Check if there's any actual availability in the data
    has_availability = (
        availability_data.exact_availability
        or availability_data.closest_availabilities
        or availability_data.other_availabilities
    )
    if not has_availability:
        return "No availability found for the requested date."

    # Filter out times within the 15-minute grace window — OpenTable rejects
    # lock requests for slots less than 15 minutes from now, so offering them
    # leads to a guaranteed failure when the user accepts.
    grace_cutoff = None
    if conv:
        try:
            now_local = get_current_time(conv).replace(tzinfo=None)
            grace_cutoff = now_local + dt.timedelta(minutes=15)
        except (TypeError, AttributeError) as e:
            conv.log.warning(
                "No current time: the 15-minute grace filter is skipped",
                error_class=type(e).__name__,
                error=str(e),
            )
    if grace_cutoff:
        availability_data.closest_availabilities = {
            t: a
            for t, a in availability_data.closest_availabilities.items()
            if t >= grace_cutoff
        }
        availability_data.other_availabilities = {
            t: a
            for t, a in availability_data.other_availabilities.items()
            if t >= grace_cutoff
        }
        if availability_data.exact_availability and requested_datetime < grace_cutoff:
            availability_data.exact_availability = None

    lines = []
    requested_time_str = requested_datetime.strftime("%H:%M")
    requested_date_str = requested_datetime.strftime("%A %d %B")
    slot_groups = (
        []
        if not availability_data.exact_availability
        else [[availability_data.exact_availability]]
    )
    slot_groups += list((availability_data.closest_availabilities or {}).values())
    slot_groups += list((availability_data.other_availabilities or {}).values())
    policy_seen = any(_slot_policy_label(group) for group in slot_groups)
    # The party these results were checked for: a per-guest amount is quoted for all of them.
    party_size = conv.state.get("availability_party_size") if conv else None
    no_table_type_requested = (
        conv is None or conv.state.get("requested_table_type") not in valid_table_types
    )

    def worth_naming(table_types):
        # Named when there's a choice or the caller asked for a table type. Told
        # "standard" alone, the agent offered "a standard table" and callers asked what
        # that meant, then got transferred.
        return bool(table_types - {"default"}) or (
            bool(table_types) and not no_table_type_requested
        )

    # Get experience availability data if present
    exp_data = (
        conv.state.get("experience_availability")
        if conv and not standard_only
        else None
    )
    experiences_enabled = exp_data is not None

    if exp_data:
        experiences_at_exact = exp_data.get("at_exact_time", {})
        experiences_at_alts = exp_data.get("at_alternatives", {})
        standard_at_exact = exp_data.get("standard_at_exact_time", False)
        standard_anywhere = exp_data.get("standard_anywhere", False)
        all_experiences = exp_data.get("all_experiences", {})
    else:
        experiences_at_exact = {}
        experiences_at_alts = {}
        standard_at_exact = True  # Default assumption when experiences not enabled
        standard_anywhere = True
        all_experiences = {}

    # Also filter experience availability within the grace window
    if grace_cutoff:
        if requested_datetime < grace_cutoff:
            experiences_at_exact = {}
            standard_at_exact = False
        if experiences_at_alts:
            experiences_at_alts = {
                t: e
                for t, e in experiences_at_alts.items()
                if dt.datetime.fromisoformat(t) >= grace_cutoff
            }

    # Seating (table types) a given experience is actually bookable in, for this
    # availability. dining_area_to_table_types is keyed {area_id: {slot_key: {tts}}}
    # where slot_key is the experience id for experience seating. Surfacing it per
    # experience stops the model implying an experience can be booked in a seating
    # it can't (e.g. "À La Carte outdoors" when it's indoor-only). See AKT20-240.
    def experience_table_types(avail, exp_id):
        key = str(exp_id)
        types = set()
        for area_dict in avail.dining_area_to_table_types.values():
            if isinstance(area_dict, dict) and key in area_dict:
                types.update(area_dict[key])
        return types

    # Seating for an experience that only appears at alternative times. The exact
    # availability doesn't carry it, so union the seating across the closest/other
    # availabilities (seating for an experience is stable across the times it runs).
    # Without this, alternative-time experiences would list no seating and the model
    # could imply an invalid experience+seating pairing. See AKT20-240.
    def experience_table_types_at_alts(exp_id):
        types = set()
        for avails in list(availability_data.closest_availabilities.values()) + list(
            availability_data.other_availabilities.values()
        ):
            for avail in avails:
                types |= experience_table_types(avail, exp_id)
        return types

    # Helper to format experience details. Each experience is annotated with the
    # seating it's actually available in, so the model never offers an invalid
    # experience+seating pairing. Pass `avail` for exact-time experiences, or
    # `use_alt_seating=True` for alternative-time experiences (whose seating is
    # sourced from the closest/other availabilities). See AKT20-240.
    def format_experience_details(
        experiences: dict,
        header: str = "Experience details:",
        avail=None,
        use_alt_seating: bool = False,
    ) -> list:
        if not experiences:
            return []
        result = [header]
        for exp_id, exp in experiences.items():
            if "formatted" in exp:
                result.append(exp["formatted"])
            else:
                result.append(
                    f"  - {exp.get('name', 'Unknown')}: {exp.get('description', '')}"
                )
            seating = (
                experience_table_types_at_alts(exp_id)
                if use_alt_seating
                else experience_table_types(avail, exp_id)
            )
            if seating:
                result.append(
                    f"  Seating for this experience: {_format_table_types_for_display(seating)}"
                )
        return result

    # Helper to check if a time slot has experiences
    def time_has_experiences(time_dt):
        time_key = (
            time_dt.strftime("%Y-%m-%dT%H:%M")
            if hasattr(time_dt, "strftime")
            else time_dt
        )
        return time_key in experiences_at_alts

    # Helper to get experience names at a time
    def get_exp_names_at_time(time_dt):
        time_key = (
            time_dt.strftime("%Y-%m-%dT%H:%M")
            if hasattr(time_dt, "strftime")
            else time_dt
        )
        if time_key not in experiences_at_alts:
            return []
        return [
            exp.get("name", f"Experience {eid}")
            for eid, exp in experiences_at_alts[time_key].items()
        ]

    # Helper to extract the directly bookable (non-experience) table types.
    #
    # dining_area_to_table_types is keyed {area_id: {slot_key: {table_types}}} where
    # slot_key is the non-experience key (the parser emits "standard"; "default" is
    # a legacy alias, see NON_EXPERIENCE_SLOT_KEYS) for a plain table, or an
    # experience id for a table only bookable AS that experience. Table types nested
    # under an experience id must NOT be surfaced as plain bookable table types:
    # doing so lets the agent offer/attempt a standard booking on an experience-only
    # slot, whose lock then returns NO_AVAILABILITY (HTTP 404), historically
    # mislabeled "slot taken by another customer". Experiences are surfaced
    # separately via "[+ experiences: ...]". See AKT20-240.
    def get_table_types(avail):
        types = set()
        for area_dict in avail.dining_area_to_table_types.values():
            for slot_key, table_types in area_dict.items():
                if slot_key in NON_EXPERIENCE_SLOT_KEYS:
                    types.update(table_types)
        return types

    # Helper to extract and format dining area names from availability
    def get_dining_areas(avail):
        """The dining areas worth naming in an availability, by their real names."""
        labels = (
            dining_area_label(avail, area_id)
            for area_id in avail.dining_area_to_table_types
        )
        return sorted({label for label in labels if label})

    # Determine scenario
    has_exact = availability_data.exact_availability is not None
    has_experiences_at_exact = bool(experiences_at_exact)
    has_experiences_anywhere = bool(all_experiences)

    # === EXACT AVAILABILITY SECTION ===
    if has_exact:
        avail = availability_data.exact_availability
        all_table_types = get_table_types(avail)
        requested_str = requested_datetime.strftime("%Y-%m-%dT%H:%M")
        entries_at_requested = _availabilities_at_time(
            availability_data, requested_str, requested_str
        )
        if not all_table_types:
            # A requested experience is the exact match, and standard tables free at the
            # same time are filed with the other entries for that time.
            for entry in entries_at_requested:
                all_table_types |= get_table_types(entry)
        types_str = _format_table_types_for_display(all_table_types)
        # A caller who asked for a standard table was told the time was free, then that it wasn't.
        standard_or_nothing_requested = (
            no_table_type_requested
            or conv.state.get("requested_table_type") == "default"
        )
        if (
            standard_or_nothing_requested
            and all_table_types
            and "default" not in all_table_types
        ):
            # Replaces the usual line, which would also say these are "available for a
            # standard booking" (non-experience) and read as standard tables being free
            table_types_line = (
                f"  No standard table is free at {requested_time_str}, only {types_str} "
                "seating. Tell the caller which seating is free at this time and check it "
                "suits them before booking."
            )
        elif worth_naming(all_table_types):
            table_types_line = (
                f"  Table types available for a standard booking: {types_str}"
            )
        else:
            table_types_line = None

        if not standard_at_exact and has_experiences_at_exact:
            # Scenario 3 & 5: Only experiences at exact time
            lines.append(
                f"✓ The requested time ({requested_time_str} on {requested_date_str}) is available, but only for experience booking(s):"
            )
            lines.extend(
                format_experience_details(experiences_at_exact, "", avail=avail)
            )
            if standard_anywhere:
                # Scenario 3: Standard available at alternatives
                lines.append("")
                lines.append(
                    "⚠️ Standard bookings are NOT available at the requested time."
                )
                lines.append("Closest availability for standard bookings:")
                # Show standard-only alternatives (handled in closest alternatives section)
            else:
                # Scenario 5: No standard anywhere
                lines.append("")
                lines.append("⚠️ No availability for standard bookings on this day.")

        else:
            # Scenarios 1, 2 and 4 and anything else: show availability, then experience extras.
            # Scenario 4 (only standard, no experiences) has none.
            lines.append(
                f"✓ The requested time ({requested_time_str} on {requested_date_str}) is available."
            )
            if table_types_line:
                lines.append(table_types_line)

            if has_experiences_at_exact:
                # Scenario 1: Both standard AND experiences at exact time. The table
                # types are for a standard booking; each experience is annotated with
                # its own seating below — experiences and table types are NOT a free
                # cross-product (an experience may only be bookable in some seatings).
                # See AKT20-240.
                lines.append("")
                lines.append("Some experiences are also available at this time:")
                lines.extend(
                    format_experience_details(experiences_at_exact, "", avail=avail)
                )

            elif standard_at_exact and has_experiences_anywhere:
                # Scenario 2: Standard at exact, experiences at alternatives.
                # Name the times. Told only "nearby", while the step prompt says to present
                # experiences even when they are not at the requested time, the agent
                # offered an experience as if it were bookable at the time asked for.
                nearby = [
                    f"{', '.join(get_exp_names_at_time(time_key))} at "
                    f"{_alternative_time(dt.datetime.fromisoformat(time_key), requested_datetime)}"
                    for time_key in sorted(experiences_at_alts)
                    if get_exp_names_at_time(time_key)
                ]
                if nearby:
                    lines.append(
                        f"  Experiences are available at nearby times, not at {requested_time_str}: "
                        f"{'; '.join(nearby)}. If you mention an experience, say the time it is "
                        "available, and do not offer it at the requested time."
                    )
                else:
                    lines.append("  Experiences are available at nearby times.")
    else:
        # No exact match
        lines.append(
            f"✗ The requested time ({requested_time_str} on {requested_date_str}) is not available."
        )

    if has_exact:
        exact_areas = set()
        for entry in entries_at_requested:
            exact_areas.update(get_dining_areas(entry))
        if exact_areas:
            lines.append(f"  Dining areas available: {', '.join(sorted(exact_areas))}")

    # === CLOSEST ALTERNATIVES SECTION ===
    if availability_data.closest_availabilities:
        lines.append("")
        if has_exact:
            # When exact time is available, alternatives are only for reference if user asks
            lines.append(
                "Closest alternative times (within 3 hours; only mention if user rejects the exact time or asks for alternatives):"
            )
        else:
            # When exact time is NOT available, alternatives should be offered
            lines.append("Closest alternative times (within 3 hours):")

        # Sort by proximity to requested time (closest first), not ascending time
        def _proximity_to_requested(item):
            time_dt = item[0]
            return abs((time_dt - requested_datetime).total_seconds())

        for time_dt, availabilities in sorted(
            availability_data.closest_availabilities.items(),
            key=_proximity_to_requested,
        ):
            time_str = _alternative_time(time_dt, requested_datetime)
            # Collect table types and dining areas for this time slot
            slot_table_types = set()
            slot_dining_areas = set()
            for avail in availabilities:
                slot_table_types.update(get_table_types(avail))
                slot_dining_areas.update(get_dining_areas(avail))

            # Build time slot description
            parts = [time_str]
            slot_has_experiences = experiences_enabled and time_has_experiences(time_dt)
            if slot_table_types:
                if worth_naming(slot_table_types):
                    types_str = _format_table_types_for_display(slot_table_types)
                    parts.append(f"(Table types: {types_str})")
            elif slot_has_experiences:
                # No directly bookable table here — this slot is experience-only.
                # Make that explicit so the agent doesn't attempt a standard booking
                # (whose lock would return NO_AVAILABILITY / HTTP 404). See AKT20-240.
                parts.append("(experience booking only)")

            if slot_dining_areas:
                areas_str = ", ".join(sorted(slot_dining_areas))
                parts.append(f"[Dining areas: {areas_str}]")

            # Add experience indicator if experiences are enabled
            if slot_has_experiences:
                exp_names = get_exp_names_at_time(time_dt)
                if exp_names:
                    parts.append(f"[+ experiences: {', '.join(exp_names)}]")

            if policy_seen:
                parts.append(
                    f"[{_slot_policy_annotation(availabilities, None, conv, party_size)}]"
                )
            lines.append(f"  • {' '.join(parts)}")

    # === OTHER AVAILABILITY SECTION ===
    # Only show other availability when exact time is NOT available
    if availability_data.other_availabilities and not has_exact:
        # Sort by proximity to requested time (closest first)
        other_times = sorted(
            availability_data.other_availabilities.keys(),
            key=lambda t: abs((t - requested_datetime).total_seconds()),
        )
        if len(other_times) > 0:
            lines.append("")
            lines.append(f"Other available times on {requested_date_str}:")
            for time_dt in other_times[:5]:  # Limit to first 5
                time_str = _alternative_time(time_dt, requested_datetime)
                # Collect table types and dining areas for this time slot
                slot_table_types = set()
                slot_dining_areas = set()
                for avail in availability_data.other_availabilities[time_dt]:
                    slot_table_types.update(get_table_types(avail))
                    slot_dining_areas.update(get_dining_areas(avail))

                # Build time slot description
                parts = [time_str]
                # Only show table types when exact time is not available
                if worth_naming(slot_table_types):
                    types_str = _format_table_types_for_display(slot_table_types)
                    parts.append(f"({types_str})")

                # Add dining area information to help with alternatives
                if slot_dining_areas:
                    areas_str = ", ".join(sorted(slot_dining_areas))
                    parts.append(f"[{areas_str}]")

                # Add experience indicator if experiences are enabled
                if experiences_enabled and time_has_experiences(time_dt):
                    exp_names = get_exp_names_at_time(time_dt)
                    if exp_names:
                        parts.append(f"[+ experiences: {', '.join(exp_names)}]")

                if policy_seen:
                    parts.append(
                        f"[{_slot_policy_annotation(availability_data.other_availabilities[time_dt], None, conv, party_size)}]"
                    )
                lines.append(f"  • {' '.join(parts)}")
            if len(other_times) > 5:
                lines.append(f"  ... and {len(other_times) - 5} more times")

    # The code surfaces the full range; the model picks what to say. A caller can hold
    # two spoken options in mind, not a list, so the rest wait for a follow-up.
    alternative_times = set(availability_data.closest_availabilities or {})
    if not has_exact:
        alternative_times |= set(availability_data.other_availabilities or {})
    if not has_exact and len(alternative_times) > 2:
        lines.append("")
        lines.append(
            "Offer at most two alternative times at a time: the most relevant to what the "
            "caller asked for (their time, day part, seating or experience). Offer others "
            "only if the caller rejects those or asks for more."
        )

    # === EXPERIENCE DETAILS AT ALTERNATIVES ===
    # Show details for experiences not at exact time
    if experiences_enabled:
        experiences_only_at_alts = {
            eid: exp
            for eid, exp in all_experiences.items()
            if eid not in experiences_at_exact
        }
        if experiences_only_at_alts:
            lines.append("")
            lines.extend(
                format_experience_details(
                    experiences_only_at_alts,
                    "Alternative experience details:",
                    use_alt_seating=True,
                )
            )

    # === NO EXPERIENCES MESSAGE ===
    # Show this message whenever we've checked for experiences (experience_availability exists)
    # and found none.
    if experiences_enabled and not has_experiences_anywhere:
        lines.append("")
        lines.append("No experience availability on this day.")

    # === NO STANDARD MESSAGE (when no exact availability) ===
    # Only show this if there's no exact availability and standard is not available anywhere
    if (
        experiences_enabled
        and not has_exact
        and not standard_anywhere
        and has_experiences_anywhere
    ):
        lines.append("")
        lines.append(
            "⚠️ No availability for standard bookings on this day. Only experiences are available."
        )

    if policy_seen:
        if availability_data.exact_availability:
            lines.append(
                f"Booking {requested_time_str}: {_slot_policy_annotation([availability_data.exact_availability], None, conv, party_size)}."
            )
        lines.append(
            "IMPORTANT — every time above states its own payment requirement. State the requirement for the selected time before booking. If a time's payment rule is unknown, don't say it's free. Check any time not listed; never inherit another slot's payment requirement."
        )

    return "\n".join(lines)


def _closed_at_requested_time() -> str:
    # The provider reports a time outside the hours the same way as a closed day,
    # so do not tell the caller the restaurant is closed all day.
    return (
        "The restaurant cannot take a booking at the requested time because it is not open "
        "for bookings then. Do not say it is closed all day unless the opening hours show "
        "that. Check the opening hours for that date, tell the caller when bookings can be "
        "made that day, and ask whether another time or another day would suit."
    )


def handle_check_availability_error_from_service(conv, error_code: ErrorCode | None):
    """Handle errors from booking_service.check_availability()"""
    if error_code == ErrorCode.INVALID_PARTY_SIZE:
        conv.log.error("Invalid party size", error_code=error_code)
        return create_error_result(
            "The party size is invalid. Ask about the number of people again."
        )
    elif error_code == ErrorCode.MISSING_PARTY_SIZE:
        conv.log.error("Missing party size in request", error_code=error_code)
        return create_error_result(
            "The party size is required. Ask about the number of people again."
        )
    elif error_code == ErrorCode.INVALID_DATE_TIME:
        conv.log.error("Invalid date or time", error_code=error_code)
        return create_error_result(
            "The date or time provided is invalid. Ask about the date and time again."
        )
    elif error_code == ErrorCode.MISSING_DATE_TIME:
        conv.log.error("Missing start date/time in request", error_code=error_code)
        return create_error_result(
            "The start date and time are required. Ask about the date and time again."
        )
    elif error_code == ErrorCode.INVALID_START_DATE_TIME:
        conv.log.error("Invalid start date/time", error_code=error_code)
        return create_error_result(too_short_notice_message(conv))
    elif error_code == ErrorCode.DATE_TIME_IN_PAST:
        conv.log.error("Date/time in past", error_code=error_code)
        return create_error_result(
            "The date and time provided is in the past. For times on or after midnight, the user might actually want to be using e.g. 'today at 1am' to refer to a date that is actually tomorrow. If that's the case here, you can just call this function again with the corrected date."
        )
    elif error_code == ErrorCode.RESTAURANT_CLOSED:
        conv.log.error(
            "Restaurant closed error encountered",
            error_code=error_code.value,
            requested_date=conv.state.get("requested_datetime", "unknown"),
            restaurant_id=get_restaurant_id(conv),
        )
        return create_error_result(_closed_at_requested_time())
    elif error_code == ErrorCode.OVER_MAX_GROUP_SIZE:
        conv.log.error("Over max group size", error_code=error_code)
        transfer_result = transfer_call(conv, "restaurant_max_group_size")
        return create_transfer_result(transfer_result)
    else:
        conv.log.error(
            "Unhandled error during availability check", error_code=error_code
        )
        transfer_result = transfer_call(
            conv,
            "check_availability_api_fail",
        )
        return create_transfer_result(transfer_result)


def validate_party_size(conv: Conversation, party_size: int):
    """
    Validate party size and check against max group size.

    Returns:
      None if valid, or a structured result (transfer/error) if invalid
    """
    try:
        if int(party_size) > get_max_party_size(conv):
            conv.state.requested_party_size = int(party_size)
            max_group_result = transfer_call(conv, "restaurant_max_group_size")
            return create_transfer_result(max_group_result)
        elif int(party_size) == 0:
            raise ValueError("Not a valid party size")
    except ValueError:
        return create_error_result(
            "You need to specify a party size. Ask the user if you don't know already."
        )
    return None


def validate_and_normalize_table_type(
    conv: Conversation, selected_table_type: str
) -> tuple[str, Any]:
    """
    Validate and normalize table type.

    Returns:
      Tuple of (normalized_table_type, error_result_or_none)
    """
    selected_table_type = table_type_value(selected_table_type)
    if selected_table_type in ["standard", "default", "-"] or is_na(
        conv, selected_table_type
    ):
        return "default", None
    elif selected_table_type not in valid_table_types:
        return None, create_error_result(
            "You must specify a valid table type and call this function again."
        )
    return selected_table_type, None


def parse_date_time(date: str, time: str) -> tuple[dt.datetime | None, Any]:
    """
    Parse and validate date and time strings.

    Returns:
      Tuple of (datetime_obj, error_result_or_none)
    """
    # Parse date
    parsed_date = None
    try:
        parsed_date = dt.date.fromisoformat(date)
    except ValueError as e:
        if "must be in range" in str(e):
            return None, create_error_result(
                "The day is out of range for the month. Ask for a different date."
            )

    if not parsed_date:
        return None, create_error_result(
            "The date you provided was in the wrong format. If you know the date requested by the user, "
            "please try calling this function again using the following format: YYYY-MM-DD. "
            "Otherwise, ask the user what day they would like to book."
        )

    # Parse time
    parsed_time = None
    try:
        parsed_time = dt.time.fromisoformat(time)
    except ValueError:
        pass

    if not parsed_time:
        return None, create_error_result(
            "The time you provided was in the wrong format. If you know the time requested by the user, "
            "please try calling this function again using the following format: HH:MM. "
            "Otherwise, ask the user what time they would like to book."
        )

    return dt.datetime.combine(parsed_date, parsed_time), None


def handle_experience_price_selection(
    conv: Conversation,
    experience_id: int,
    date: str,
    time: str,
    party_size: int,
    datetime_str: str,
):
    """
    Handle experience selection and check if multiple price options need to be selected.

    Returns:
      None if no price selection needed, or a result dict if flow needs to transition
    """
    if not experience_id:
        return None

    active_experiences = conv.state.get("active_experiences") or {}
    if experience_id not in active_experiences:
        return None

    conv.write_metric("EXPERIENCES_REQUESTED", write_once=True)
    selected_experience = active_experiences[experience_id]
    conv.state.selected_experience = selected_experience
    # Project-specific prompts read $selected_experience_formatted; select_booking_slot reads
    # it to know an experience was picked on this call.
    conv.state.selected_experience_formatted = selected_experience["formatted"]
    conv.state.selected_experience_name = selected_experience["name"]
    conv.write_metric(
        "SELECTED_EXPERIENCE_NAME",
        value=conv.state.selected_experience_name,
        write_once=True,
    )
    conv.state.pop("party_size_per_price_type", None)

    if price_info := conv.state.selected_experience.get("price_info"):
        if len(price_info["prices"]) != 1:
            # Multiple price options - need user to select
            conv.state.experience_price_options = price_info["prices"]
            conv.state.datetime_str = datetime_str
            conv.state.experience_id = experience_id
            conv.state.date = date
            conv.state.time = time
            conv.state.party_size = party_size
            return create_normal_result(
                "This experience has multiple price options. Let the user to select how many party members will want which option.",
                outcome="price_selection_required",
            )

        # Single price option - calculate total
        conv.state.total_price = price_info["prices"][0]["min_unit_amount"] * party_size
        conv.state.party_size_per_price_type = [
            {"id": price_info["prices"][0]["price_id"], "count": party_size}
        ]

    return None


def check_table_type_availability(
    conv: Conversation,
    availability_data,
    datetime_str: str,
    selected_table_type: str,
    experience_id,
    requested_datetime_str: str,
    date: str,
    time: str,
    party_size: int,
    table_type_requested: bool = True,
):
    """
    Check if the requested table type is available and handle alternatives if not.

    Args:
        requested_datetime_str: ISO local datetime for the requested slot (YYYY-MM-DDTHH:MM),
            same value the caller stores in conv.state.requested_datetime after check_availability.
            Callers must always pass this (e.g. select_booking_slot uses state or datetime_str).
        table_type_requested: False when the caller never asked for a table type and
            selected_table_type is only the "default" fallback.

    Returns:
      Structured result with outcome for caller to handle transitions
    """
    availability = get_availability_at_time(
        availability_data,
        datetime_str,
        selected_table_type,
        experience_id,
        requested_datetime_str,
    )

    if not availability:
        # Table type not available at requested time, check what is available
        availability_any_type = get_availability_at_time(
            availability_data, datetime_str, None, experience_id, requested_datetime_str
        )

        if availability_any_type:
            # Extract available table types from every entry at this time, not just the one
            # found: an experience entry can come before free bar seating in another dining area
            entries = _availabilities_at_time(
                availability_data, datetime_str, requested_datetime_str
            )
            available_table_types = set()
            for entry in entries:
                for area_dict in entry.dining_area_to_table_types.values():
                    for exp_id, table_types in area_dict.items():
                        # Only surface seating that matches the requested booking type
                        if _matches_slot_key(exp_id, experience_id):
                            available_table_types.update(table_types)

            conv.state.available_table_types = sorted(
                available_table_types & valid_table_types
            )
            available_types = ", ".join(
                spoken_table_type(t) for t in conv.state.available_table_types
            )

            # Get alternative times for requested table type (sorted by proximity to requested time)
            alt_times = []
            if availability_data and availability_data.closest_availabilities:
                try:
                    ref_dt = dt.datetime.fromisoformat(
                        requested_datetime_str.replace("Z", "").split("+")[0].strip()
                    )
                except ValueError, TypeError:
                    ref_dt = None
                if ref_dt is not None:

                    def _proximity_key(t):
                        t_naive = t.replace(tzinfo=None) if t.tzinfo else t
                        return abs((t_naive - ref_dt).total_seconds())

                    keys_sorted = sorted(
                        availability_data.closest_availabilities.keys(),
                        key=_proximity_key,
                    )
                else:
                    keys_sorted = sorted(
                        availability_data.closest_availabilities.keys()
                    )
                for time_dt in keys_sorted:
                    alt_avail = get_availability_at_time(
                        availability_data,
                        time_dt.strftime("%Y-%m-%dT%H:%M"),
                        selected_table_type,
                        experience_id,
                        requested_datetime_str,
                    )
                    if alt_avail:
                        chosen = dt.datetime.fromisoformat(datetime_str)
                        alt_times.append(_alternative_time(time_dt, chosen))

            # Format table type name for user-facing message
            table_type_display = spoken_table_type(selected_table_type)

            # Standard was only the fallback, so "standard is unavailable" would contradict
            # the time having just been offered as available
            if not table_type_requested and available_types:
                return create_normal_result(
                    (
                        f"At this time the seating free is: {available_types}. Tell the user "
                        "which seating is free and ask if that suits them before going ahead; do "
                        "not say the time is unavailable. If they agree, call handle_select_booking_slot "
                        "again with that selected_table_type. If not, offer to check another time "
                        "or day. If the user gives a synonym (e.g., 'indoors', 'outside seating'), "
                        "map it to the closest valid value."
                    ),
                    outcome="table_type_alternatives_offered",
                )

            # Offer only what the data backs. available_types is empty when the slot holds
            # nothing for this booking type (e.g. an experience-only slot on a standard
            # booking); claiming other table types then had the caller asking for options
            # that don't exist, and the call looped (HSP-16655).
            message = (
                f"**IMPORTANT: The requested {table_type_display} seating is not available at "
                "the requested time.** "
            )
            if available_types:
                message += (
                    "However, there are other table types available at the requested time: "
                    f"{available_types}. "
                )
            if alt_times:
                message += (
                    f"{'Also' if available_types else 'However'}, {table_type_display} seating is "
                    f"available at these alternative times: {', '.join(alt_times)}. "
                )
            else:
                message += (
                    f"Unfortunately, {table_type_display} seating is not available within 3 hours "
                    "of the requested time. "
                )

            if available_types and alt_times:
                choice = (
                    "either a different table type at the requested time, or the requested "
                    "table type at an alternative time"
                )
            elif available_types:
                choice = "a different table type at the requested time"
            elif alt_times:
                choice = f"{table_type_display} seating at one of the alternative times"
            else:
                choice = None

            if choice:
                message += (
                    "You MUST explicitly state that their requested table type is unavailable "
                    f"before presenting alternatives. Let the user choose {choice}. Once they make "
                    "a choice, call handle_select_booking_slot with the appropriate parameters. "
                )
            else:
                message += (
                    "Tell the user their requested seating isn't available then, and offer to "
                    "check a different time or day. If they give one, call "
                    "handle_check_availability with it. "
                )

            if available_types:
                message += (
                    "If the user gives a synonym (e.g., 'indoors', 'outside seating'), map it to "
                    "the closest valid value."
                )
            else:
                message += "No other seating is free at the requested time, so do not offer or imply any."

            return create_normal_result(
                message, outcome="table_type_alternatives_offered"
            )
        else:
            # No availability at requested time at all — format availability_data already stored on state
            ref_str = (
                requested_datetime_str or datetime_str or f"{date}T{time}"
            ).strip()
            try:
                requested_dt = dt.datetime.fromisoformat(ref_str)
            except ValueError, TypeError, AttributeError:
                requested_dt = dt.datetime.combine(
                    dt.date.fromisoformat(date), dt.time.fromisoformat(time)
                )

            availability_summary = format_availability_for_llm(
                availability_data, requested_dt, conv
            )
            # Return formatted availability information for LLM
            experience_note = ""
            exp_data = conv.state.get("experience_availability")
            if exp_data and exp_data.get("all_experiences"):
                # Only prompt to present experiences if they're available at the exact requested time
                experiences_at_exact = exp_data.get("at_exact_time", {})
                if experiences_at_exact:
                    experience_note = "\n\nIMPORTANT: Experiences are available at the exact requested time. You MUST present these experience options to the user and let them choose between standard booking and experience options."
                # If experiences are only at alternatives, don't add a note - let the availability data speak for itself

            return create_error_result(
                f"There is no availability for the requested time. Please choose another time. Here is the availability data below:\n{availability_summary}{experience_note}{short_notice_note(conv)}\n\nPresent this information to the user naturally and help them choose a time. No slot is held: once they choose, call handle_select_booking_slot for that slot before asking for a name or number."
            )

    # Table type is available - proceed to lock the slot
    return _temporarily_lock_slot(
        conv, date, time, party_size, selected_table_type, availability_data
    )


# The held slot's deposit / no-show fee, quoted again by finalize_booking.
PAYMENT_AMOUNT_STATE_KEYS = (
    "deposit_amount",
    "deposit_per_person",
    "deposit_denominator",
    "deposit_currency",
    "no_show_fee_amount",
    "no_show_fee_per_person",
    "no_show_fee_denominator",
    "no_show_fee_currency",
)

# What finalize_booking and the booking review read about the held slot, kept with its token.
HELD_SLOT_STATE_KEYS = (
    "date",
    "time",
    "party_size",
    "datetime_str",
    "table_type",
    "restaurant_selected_availability",
    "cancellation_type",
    "selected_experience",
    "selected_experience_name",
    "party_size_per_price_type",
    "total_price",
    "prepayment_amount",
    *PAYMENT_AMOUNT_STATE_KEYS,
    "dining_area_id",
    "dining_area_name",
    "dining_area_key",
    "res_token",
)


def slot_at_site(
    conv, datetime_str, party_size, experience_id, table_type, dining_area_key=None
) -> dict:
    """A slot at the call's current site, as a payment quote or a hold is matched to it.

    dining_area_key is the area the caller asked for (requested_area_key), None for none: a
    hold in one area is not the slot picked for another.
    """
    return {
        "site": conv.variant_name,
        "datetime_str": datetime_str,
        "party_size": int(party_size),
        "experience_id": str(experience_id or 0),
        "table_type": table_type,
        "dining_area_key": dining_area_key,
    }


def remember_held_slot(conv):
    """Keep the slot just held, with its token and what is read about it, as held_slot.

    A later pick of another slot clears res_token, so finalize books only the slot picked
    last; picking this slot again keeps this hold instead of locking it again. The OpenTable
    connector has no lock release, so a hold replaced by a new one is left to lapse.
    """
    state = conv.state
    previous = state.get("held_slot")
    if previous and previous["state"].get("res_token") != state.get("res_token"):
        conv.log.info(
            "Hold replaced by a new one; the earlier lock lapses", **previous["slot"]
        )
    experience_id = (state.get("selected_experience") or {}).get("experience_id")
    state.held_slot = {
        "slot": slot_at_site(
            conv,
            state.get("datetime_str"),
            state.get("party_size"),
            experience_id,
            state.get("table_type"),
            state.get("dining_area_key"),
        ),
        "state": {
            key: deepcopy(value)
            for key in HELD_SLOT_STATE_KEYS
            if (value := state.get(key)) is not None
        },
    }


def _policy_amount_text(
    conv: Conversation, policy, party_size, state_prefix: str
) -> str:
    """ " of <amount>" for a deposit or no-show fee, kept in state under state_prefix for
    finalize_booking; "" when no amount can be quoted.

    A per-guest amount (depositType "PerGuest") is multiplied by the party size.
    """
    if not (policy and policy.amount):
        conv.log.warning(
            "Amount not found in cancellation policy",
            policy_type=policy.type if policy else None,
            has_policy=policy is not None,
        )
        return ""
    per_person = None
    total = policy.amount
    if policy.deposit_type == "PerGuest":
        if not party_size:
            conv.log.error(
                "Per-guest amount with no party size; not quoted", policy_id=policy.id
            )
            return ""
        per_person = policy.amount
        total = policy.amount * int(party_size)
    # OpenTable can leave out the denominator and currency.
    denominator = policy.denominator or DEFAULT_CURRENCY_DENOMINATOR
    currency_code = policy.currency or get_site_currency(conv)
    # With no currency known the amount is not quoted (get_site_currency logs it).
    if not currency_code:
        return ""
    conv.state[f"{state_prefix}amount"] = total
    if per_person is not None:
        conv.state[f"{state_prefix}per_person"] = per_person
    conv.state[f"{state_prefix}denominator"] = denominator
    conv.state[f"{state_prefix}currency"] = currency_code
    text = f" of {spoken_policy_amount(total, per_person, denominator, currency_code)}"
    conv.log.info(
        "Policy amount extracted and stored",
        policy_type=policy.type,
        amount=policy.amount,
        deposit_type=policy.deposit_type,
        party_size=party_size,
        total=total,
        denominator=denominator,
        currency=currency_code,
        formatted_amount=text,
    )
    return text


def _handle_payment_requirement(
    conv: Conversation,
    cancellation_type: str,
    availability=None,
    experience_id=None,
    party_size=None,
):
    """
    Handle payment requirement messaging for different cancellation types.
    Returns a structured result with outcome for flow navigation.
    """
    # Amounts kept for a slot evaluated earlier must not be quoted for this one.
    for key in PAYMENT_AMOUNT_STATE_KEYS:
        conv.state.pop(key, None)

    if (
        cancellation_type in PAYMENT_POLICIES
        and is_write_enabled(conv)
        and not get_sms_enabled(conv)
    ):
        return _payment_followup_unavailable(conv, cancellation_type)

    policy = None
    if availability:
        policy_key = str(experience_id) if experience_id else "default"
        policy = availability.cancellation_policies.get(policy_key)
        conv.log.info(
            "Reading amount from cancellation policy",
            policy_key=policy_key,
            has_policy=policy is not None,
            policy_type=policy.type if policy else None,
            policy_amount=policy.amount if policy else None,
            policy_denominator=policy.denominator if policy else None,
            policy_currency=policy.currency if policy else None,
            policy_deposit_type=policy.deposit_type if policy else None,
        )

    if cancellation_type == "Deposit":
        deposit_amount_str = (
            _policy_amount_text(conv, policy, party_size, "deposit_")
            if availability
            else ""
        )
        return create_normal_result(
            f"""This booking requires a deposit{deposit_amount_str} to be completed.""",
            outcome="deposit_required",
        )

    if cancellation_type == "Hold":
        # For Hold policies, the amount field represents the no-show fee
        no_show_fee_str = (
            _policy_amount_text(conv, policy, party_size, "no_show_fee_")
            if availability
            else ""
        )
        if no_show_fee_str:
            return create_normal_result(
                f"""This booking requires a credit card hold to be completed. If you don't show up, a no-show fee{no_show_fee_str} will be charged to your card.""",
                outcome="card_hold_required",
            )
        else:
            return create_normal_result(
                """This booking requires a credit card hold to be completed.""",
                outcome="card_hold_required",
            )

    if cancellation_type == "Prepayment":
        # Format total price
        if conv.state.selected_experience:
            price_info = conv.state.selected_experience["price_info"]
            currency_code = price_info["currency_code"]
            multiplier = price_info["multiplier"]
            formatted_price = spoken_amount(
                conv.state.total_price, multiplier, currency_code
            )
            conv.write_metric("PRE_PAYMENT_REQUIRED", write_once=True)
            # Not read in this template: project-specific payment wording reads it
            conv.state.prepayment_amount = conv.state.total_price
            return create_normal_result(
                f"""This booking requires a pre-payment of {formatted_price} to be completed.""",
                outcome="prepayment_required",
            )

    return None


SLOT_LOCKED_MESSAGE = "You have temporarily reserved the slot, but in order to complete the booking, you will need to collect a few more details. You do not need to inform the user about this, but avoid telling them you have completed the booking or anything along those lines, just continue with the details collection as instructed."


def _temporarily_lock_slot(
    conv: Conversation,
    date: str,
    time: str,
    party_size: int,
    selected_table_type: str,
    availability_data,
    skip_payment_check=False,
):
    if error_result := validate_party_size(conv, party_size):
        return error_result

    parsed_datetime, error_result = parse_date_time(date, time)
    if error_result:
        return error_result

    datetime_str = parsed_datetime.strftime("%Y-%m-%dT%H:%M")

    # Store booking details in state for later use (e.g., in payment_requirement_accepted)
    conv.state.date = date
    conv.state.time = time
    conv.state.party_size = party_size
    conv.state.datetime_str = datetime_str

    experience_id = (conv.state.get("selected_experience") or {}).get("experience_id")

    # Check if the requested time is available
    requested_datetime_str = conv.state.get("requested_datetime")
    availability = get_availability_at_time(
        availability_data,
        datetime_str,
        selected_table_type,
        experience_id,
        requested_datetime_str,
    )
    if not availability:
        # Not an availability description: the agent took one as the slot being held, went on
        # to the name, and the booking failed at the end.
        return slot_not_held_result(date, time)

    conv.state.restaurant_selected_availability = availability.model_dump(mode="json")
    conv.state.table_type = selected_table_type
    conv.write_metric("REQUESTED_TABLE_TYPE", selected_table_type)

    # Check cancellation policy
    cancellation_type = get_cancellation_policy_from_availability(
        availability, experience_id
    )
    # Always record this slot's policy, including none: a caller who turned down a
    # deposit slot and took a free one was told the free table was pending payment.
    conv.state.cancellation_type = cancellation_type
    if (
        cancellation_type in PAYMENT_POLICIES
        and is_write_enabled(conv)
        and not get_sms_enabled(conv)
    ):
        return _payment_followup_unavailable(conv, cancellation_type)
    if cancellation_type:
        conv.write_metric("BOOKING_CANCELLATION_POLICY", cancellation_type.upper())
        # Evaluated again once accepted (skip_payment_check), so the amount kept for the
        # confirmation is this slot's even if another slot was quoted in between.
        payment_result = _handle_payment_requirement(
            conv, cancellation_type, availability, experience_id, party_size
        )
        if payment_result and not skip_payment_check:
            return payment_result

    held = conv.state.get("held_slot")
    slot = slot_at_site(
        conv,
        datetime_str,
        party_size,
        experience_id,
        selected_table_type,
        conv.state.get("dining_area_key"),
    )
    if held and held["slot"] == slot:
        # The slot held earlier in the call, evaluated again: its hold is kept, not locked again.
        conv.log.info(
            "Slot held earlier in the call picked again; its hold is kept", **slot
        )
        conv.state.res_token = held["state"]["res_token"]
        remember_held_slot(conv)
        return create_normal_result(SLOT_LOCKED_MESSAGE, outcome="slot_locked")

    booking_service = get_booking_service(conv)

    dining_area_id = conv.state.get("dining_area_id")
    request = LockBookingSlotRequest(
        restaurant_id=get_restaurant_id(conv),
        party_size=int(party_size),
        start_datetime=parsed_datetime,
        table_type=selected_table_type,
        experience_id=experience_id,
        dining_area_id=int(dining_area_id) if dining_area_id else None,
    )

    response = booking_service.lock_booking_slot(request)

    if not response.success:
        if response.error_code == ErrorCode.NO_AVAILABILITY:
            # NO_AVAILABILITY on lock does NOT necessarily mean a real customer took
            # the slot. It also fires when the requested slot/combination was never
            # bookable — e.g. a standard booking on an experience-only slot, or an
            # invalid {table_type, experience} pairing (see AKT20-240). Log the full
            # lock request so the cause is unambiguous instead of always reading as
            # "taken by another customer".
            conv.log.warning(
                "Lock returned NO_AVAILABILITY: requested slot/combination could not be "
                "locked (genuine contention OR an unavailable combination — not "
                "necessarily taken by another customer)",
                start_datetime=request.start_datetime.isoformat(),
                party_size=request.party_size,
                table_type=request.table_type,
                experience_id=request.experience_id,
            )
            transfer_result = transfer_call(
                conv,
                # Handoff reason (analytics label only — does not drive the caller
                # utterance). Named for the actual cause: the lock returned
                # NO_AVAILABILITY, which is not necessarily genuine contention.
                "slot_unavailable_at_lock",
            )
            if is_deflected_handoff(transfer_result):
                # No handoff happened, so the caller may still want another time.
                transfer_result["content"] += (
                    " No slot is held. If the caller wants another time, call start_make_booking "
                    "and check availability again before asking for a name or number."
                )
            return create_transfer_result(transfer_result)
        elif response.error_code == ErrorCode.MISSING_PARTY_SIZE:
            conv.log.error("Party size is missing", error_code=response.error_code)
            return create_error_result(
                "The party size is required. Ask about the number of people again."
            )
        elif response.error_code == ErrorCode.INVALID_PARTY_SIZE:
            conv.log.error("Invalid party size", error_code=response.error_code)
            return create_error_result(
                "The party size is invalid. Ask about the number of people again."
            )
        elif response.error_code == ErrorCode.INVALID_START_DATE_TIME:
            conv.log.error("Invalid start date/time", error_code=response.error_code)
            return create_error_result(too_short_notice_message(conv))
        elif response.error_code == ErrorCode.DATE_TIME_IN_PAST:
            conv.log.error("Date/time in past", error_code=response.error_code)
            return create_error_result(
                "The date and time provided is in the past. Ask about the date and time again."
            )
        elif response.error_code == ErrorCode.RESTAURANT_CLOSED:
            conv.log.error("Restaurant closed", error_code=response.error_code)
            # Explain using this slot's day and hours; the hours can say open while the
            # provider refuses the time.
            return create_error_result(
                handle_restaurant_closed(conv, date, time)
                or _closed_at_requested_time()
            )
        elif response.error_code == ErrorCode.OVER_MAX_GROUP_SIZE:
            conv.log.error("Over max group size", error_code=response.error_code)
            conv.state.requested_party_size = int(party_size)
            max_group_result = transfer_call(conv, "restaurant_max_group_size")
            return create_transfer_result(max_group_result)
        else:
            conv.log.error(
                "Unhandled error during reservation", error_code=response.error_code
            )
            transfer_result = transfer_call(
                conv,
                "lock_slot_api_fail",
            )
            return create_transfer_result(transfer_result)

    if response.data and response.data.reservation_token:
        conv.write_metric("SLOT_LOCK_SUCCESSFUL")
        # Don't delete availability_data - it may still be needed for cancellation policy checks
        conv.state.res_token = response.data.reservation_token
        remember_held_slot(conv)

        return create_normal_result(SLOT_LOCKED_MESSAGE, outcome="slot_locked")


def _payment_requirement_accepted(
    conv: Conversation,
    date: str,
    time: str,
    party_size: int,
    availability_data=None,
    table_type="default",
):
    # A requirement quoted for one party size, accepted after a check for another, is not held
    # from that check's results: the agent checks this party size first.
    checked_party_size = conv.state.get("availability_party_size")
    if checked_party_size not in (None, int(party_size)):
        return party_size_not_checked_result(date, time, checked_party_size, party_size)

    # Get availability data
    if not availability_data:
        # Fetch availability data if not provided
        from functions.check_availability import _check_availability

        result = _check_availability(
            conv, date, time, party_size, "-", "[]", keep_site=True
        )
        if conv.state.get("cross_sell_offered_site"):
            # Nothing here, so the times saved are a sister site's: the caller hears about it first.
            return result
        availability_data = conv.state.get("availability_data")
        if not availability_data:
            return create_error_result(
                "Unable to check availability. Please try again."
            )

    # Normalize table type: convert "standard" to "default"
    if table_type == "standard":
        table_type = "default"
    # If table_type is "-" or None, default to "default"
    if not table_type or table_type == "-":
        table_type = "default"

    # Proceed directly to lock the slot with the specified table type
    # The table type should already be determined (either explicitly selected or defaulted to "default")
    # Skip payment check since user has already accepted the payment requirement
    return _temporarily_lock_slot(
        conv,
        date,
        time,
        party_size,
        table_type,
        availability_data,
        skip_payment_check=True,
    )


def check_cancellation_policy(
    conv: Conversation,
    datetime_str: str,
    experience_id: int,
    date,
    time,
    party_size,
    availability_data,
):
    """Check cancellation policy from structured availability data."""
    availability_data, check_result = availability_data_for_slot(
        conv,
        availability_data,
        date,
        time,
        party_size,
        datetime_str,
        "-",
        str([experience_id]) if experience_id else "[]",
    )
    if not availability_data:
        return check_result

    requested_datetime_str = conv.state.get("requested_datetime")
    availability = get_availability_at_time(
        availability_data, datetime_str, None, experience_id, requested_datetime_str
    )
    if not availability:
        # No entry means nothing to read the terms from, not nothing to pay.
        return slot_not_held_result(date, time)
    cancellation_type = get_cancellation_policy_from_availability(
        availability, experience_id
    )
    conv.state.cancellation_type = cancellation_type

    conv.write_metric(
        "BOOKING_CANCELLATION_POLICY",
        conv.state.cancellation_type.upper()
        if conv.state.cancellation_type
        else "NONE",
    )

    # Handle payment requirements using shared helper function
    if conv.state.cancellation_type:
        payment_result = _handle_payment_requirement(
            conv, conv.state.cancellation_type, availability, experience_id, party_size
        )
        if payment_result:
            return payment_result

    # Get table type from state (default to "default" if not set)
    table_type = conv.state.get("table_type", "default")
    return _payment_requirement_accepted(
        conv,
        date=date,
        time=time,
        party_size=party_size,
        availability_data=availability_data,
        table_type=table_type,
    )


def short_notice_note(conv) -> str:
    """The note telling the agent to explain a time moved for short notice, or "" when it wasn't."""
    if not conv.state.get("booking_time_adjusted_short_notice"):
        return ""
    return "\n\nIMPORTANT: The requested time was too short notice (less than 15 minutes away). You MUST explain this to the user and let them know the time has been adjusted. For example: 'I'm sorry, but we need at least 15 minutes notice for bookings. The earliest I can book for you is [adjusted time].'"


def too_short_notice_message(conv) -> str:
    """Tell the agent the earliest bookable time when a request is too soon.

    "Ask about the date and time again" left the agent asking "what time would work?"
    over and over, so the caller guessed at times with no idea what was allowed.
    """
    now = get_current_time(conv).replace(tzinfo=None)
    # The same earliest time the availability search and the booking service use.
    earliest = nearest_possible_booking_time(now, now)
    day = (
        "today"
        if earliest.date() == now.date()
        else f"on {earliest.strftime('%A %d %B')}"
    )
    return (
        "Bookings need at least 15 minutes' notice, so that time is too soon. "
        f"The earliest time that can be booked is {earliest.strftime('%H:%M')} {day}. "
        "Tell the caller this, offer to check that time or a later one, and ask which time they "
        "would like."
    )


def _policy_label(policy_type: str | None) -> str | None:
    """Caller-facing description of a cancellation policy, or None if there is none."""
    if not policy_type:
        return None
    return POLICY_DISPLAY_LABELS.get(policy_type, f"requires {policy_type}")


def _slot_policy_label(availabilities, experience_id=None) -> str | None:
    """Policy label for a time slot, which may hold several Availability entries."""
    for avail in availabilities or []:
        label = _policy_label(
            get_cancellation_policy_from_availability(avail, experience_id)
        )
        if label:
            return label
    return None


def every_slot_requires_payment(availability_data) -> bool:
    """True only when every available slot carries a payment requirement from the API.

    A slot with no policy data is unknown, not free, so it keeps this False: a site
    is only ruled out when the API has said every one of its times needs payment.
    """
    if not availability_data:
        return False
    slots = []
    if availability_data.exact_availability:
        slots.append([availability_data.exact_availability])
    slots.extend((availability_data.closest_availabilities or {}).values())
    slots.extend((availability_data.other_availabilities or {}).values())
    return bool(slots) and all(_slot_policy_label(avs) for avs in slots)


def _slot_policy_annotation(
    availabilities, experience_id=None, conv=None, party_size=None
) -> str:
    """What to tell the agent about a slot's payment requirement.

    A slot is only described as free when the API returned an explicit "None"
    policy for it. The availability parser records a policy only when the API
    sends one, so an empty mapping means nothing was returned — not that there is
    no requirement — and telling a caller "no deposit" on that basis would be a
    claim made on missing data. Any real requirement is still caught when the
    table is held.
    """
    label = _slot_policy_label(availabilities, experience_id)
    if label:
        return label + _slot_policy_amount(
            availabilities, experience_id, conv, party_size
        )
    for avail in availabilities or []:
        policies = getattr(avail, "cancellation_policies", None)
        if isinstance(policies, dict) and any(
            getattr(policy, "type", None) == "None" for policy in policies.values()
        ):
            return NO_POLICY_LABEL
    return UNCONFIRMED_POLICY_LABEL


def _slot_policy_amount(
    availabilities, experience_id=None, conv=None, party_size=None
) -> str:
    """The amount the API gave for a deposit or no-show fee, so the caller hears it up front.

    A per-guest amount is quoted for the whole party, so only with the party size known; an
    amount with no currency from the API or the site is not quoted.
    """
    key = str(experience_id) if experience_id else "default"
    for avail in availabilities or []:
        policy = (getattr(avail, "cancellation_policies", None) or {}).get(key)
        amount = getattr(policy, "amount", None)
        if getattr(policy, "type", None) not in {"Deposit", "Hold", "NoShowFee"}:
            continue
        if (
            not isinstance(amount, (int, float))
            or isinstance(amount, bool)
            or amount <= 0
        ):
            continue
        per_person = None
        total = amount
        if getattr(policy, "deposit_type", None) == "PerGuest":
            if not party_size:
                return ""
            per_person = amount
            total = amount * int(party_size)
        denominator = (
            getattr(policy, "denominator", None) or DEFAULT_CURRENCY_DENOMINATOR
        )
        currency = getattr(policy, "currency", None) or (
            get_site_currency(conv) if conv else None
        )
        if not currency:
            return ""
        return f" of {spoken_policy_amount(total, per_person, denominator, currency)}"
    return ""


# A change's own term for a time on the card hold the booking already has; not a provider's.
BOOKING_HOLD = "BookingHold"

POLICY_DISPLAY_LABELS = {
    "Deposit": "requires a deposit",
    "Prepayment": "requires payment upfront",
    "Hold": "requires card details to hold the table",
    "NoShowFee": "has a no-show fee",
    BOOKING_HOLD: "same card hold as the booking has now",
}

NO_POLICY_LABEL = "requires no deposit or card details"

UNCONFIRMED_POLICY_LABEL = "payment requirement not confirmed"


def _payment_followup_unavailable(conv, cancellation_type):
    # This is a blocked payment outcome, not permission to transfer or send SMS.
    # Retain the provider's requirement; no alternative delivery path is invented.
    result = create_error_result(
        "Explain in the current conversation language that this reservation requires "
        "the returned payment or card follow-up, which cannot be completed on this call. "
        "No reservation or payment was completed by this attempt. Do not offer a text, "
        "collect a texting destination, promise a payment link, or collect card details. "
        "Continue using only actual known phone steps; if none are known, say so. "
        "The caller may choose another available option or request help from the restaurant team; "
        "do not transfer or make a staff offer without their request.",
        reason="payment_followup_unavailable",
    )
    return {
        **result,
        "outcome": "payment_followup_unavailable",
        "payment_requirement": cancellation_type,
    }
