import datetime as dt
import json
import time
from dataclasses import asdict
from enum import Enum

from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.booking_service import CheckAvailabilityRequest, get_booking_service
from functions.config_utils import (
    get_current_time,
    get_make_booking_enabled,
    get_max_party_size,
    get_restaurant_id,
    get_v2_availability_enabled,
)
from functions.confirm_cancel_modify_utils import (
    _whole,
    experience_on_change,
    get_booking_experience,
    resolve_booking,
)
from functions.cross_sell_utils import (
    SISTER_RESTAURANT_STEP,
    _switch_back_to_original,
    go_to_asked_site,
    handle_cross_sell_or_fully_booked,
    site_display_name,
)
from functions.large_party_service import (
    RestaurantHandoffLargePartyService,
    get_large_party_service,
)
from functions.make_booking_utils import (
    BOOKING_HOLD,
    NON_EXPERIENCE_SLOT_KEYS,
    _availabilities_at_time,
    _matches_slot_key,
    format_availability_for_llm,
    get_availability_at_time,
    get_nearest_possible_booking_time,
    handle_check_availability_error_from_service,
    handle_restaurant_closed,
    parse_date_time,
    parse_experience_ids,
    short_notice_note,
)
from functions.provider_utils import resolve_conversation_provider
from functions.result_helpers import (
    create_error_result,
    create_normal_result,
    create_transfer_result,
)
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import table_type_value, valid_table_types
from functions.write_booking_metric import write_booking_metric
from functions.write_confirmation_utils import _digest

# The readback is the confirmation question; asking first makes the caller say yes twice.
MODIFY_READBACK_NEXT = (
    "The requested change is available: call handle_modify_booking now with "
    "caller_confirmed=false and say its readback. Do not ask your own confirmation first."
)


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the make_booking flow — use {{ft:handle_check_availability}} inside that flow instead."
)
def check_availability(conv: Conversation):
    pass


def _check_availability(
    conv,
    date,
    time,
    party_size,
    selected_table_type,
    selected_experience_ids,
    keep_site=False,
    modify_context=None,
):
    """Check availability and format results for LLM consumption.

    keep_site: re-fetch for the slot already chosen, so stay on the current (maybe sister) site.
    """
    conv.state.booking_time_adjusted_short_notice = False
    # First, so the gates below read the caller's own site, not a sister site.
    if modify_context is None:
        conv.state.restaurant_modify_availability = None
        conv.state.restaurant_modify_write_authorization = None
    if not keep_site:
        _reset_cross_sell(conv)
        go_to_asked_site(conv)

    if conv.state.get("cca_intent") != "modify":
        off = connector_flows.switched_off(conv, "make_booking")
        if off:
            return create_transfer_result(off)
    if conv.state.get("cca_intent") != "modify" and not get_make_booking_enabled(conv):
        return create_transfer_result(transfer_call(conv, "make_booking_disabled"))

    # Normalize table type: "standard" is the internal "default", "high-top" is "highTop"
    selected_table_type = table_type_value(selected_table_type)

    # What the caller asked for ("-" if nothing). Only the caller's own check records it:
    # table_type below is overwritten with the type being held once a slot is picked.
    if not keep_site:
        conv.state.requested_table_type = selected_table_type
    conv.state.table_type = selected_table_type

    try:
        party_size_int = int(party_size)
    except ValueError, TypeError:
        party_size_int = 0
    if party_size_int < 1:
        return create_error_result(
            "You need to specify a party size. Ask the user if you don't know already."
        )

    conv.state.requested_party_size = party_size_int
    max_party = get_max_party_size(conv)
    if party_size_int > max_party:
        # An existing booking can't become an event inquiry; the restaurant handles it.
        if conv.state.get("cca_intent") == "modify":
            return create_transfer_result(
                transfer_call(conv, "restaurant_max_group_size")
            )
        return over_max_party_result(conv, party_size_int, max_party)

    is_amend = conv.state.get("cca_intent") == "modify"
    if not is_amend and not conv.state.get("booking_initiated_written"):
        if conv.state.get("had_successful_booking"):
            write_booking_metric(conv, "BOOKING_INITIATED_MULTIPLE", None, True)
        else:
            write_booking_metric(conv, "BOOKING_INITIATED", None, True)
        conv.state.booking_initiated_written = True

    datetime_obj, error = parse_date_time(date, time)
    if error:
        return error
    if datetime_obj < get_current_time(conv).replace(tzinfo=None) - dt.timedelta(
        hours=1
    ):
        return create_error_result(
            "The date and time provided is in the past. For times on or after midnight, the user might actually want to be using e.g. 'today at 1am' to refer to a date that is actually tomorrow. If that's the case here, you can just call this function again with the corrected date."
        )

    conv.state.booking_time_adjusted_short_notice = datetime_obj < get_current_time(
        conv
    ).replace(tzinfo=None) + dt.timedelta(minutes=15)
    adjusted_datetime = get_nearest_possible_booking_time(conv, datetime_obj)
    adjusted_datetime_str = adjusted_datetime.strftime("%Y-%m-%dT%H:%M")

    # Round up to nearest 5 minutes when writing metrics to avoid unreadable Amazon QuickSight reports
    rounded_datetime_for_metrics = datetime_obj.replace(second=0, microsecond=0)
    minute_remainder = rounded_datetime_for_metrics.minute % 5
    has_sub_minute_precision = datetime_obj.second != 0 or datetime_obj.microsecond != 0
    if minute_remainder != 0 or has_sub_minute_precision:
        minutes_to_add = (5 - minute_remainder) % 5
        if minutes_to_add == 0:
            minutes_to_add = 5
        rounded_datetime_for_metrics += dt.timedelta(minutes=minutes_to_add)

    conv.write_metric(
        "ORIGINAL_DATE", rounded_datetime_for_metrics.strftime("%Y/%m/%d")
    )
    conv.write_metric("ORIGINAL_TIME", rounded_datetime_for_metrics.strftime("%H:%M"))
    conv.write_metric("BOOKING_COVERS", party_size)

    # No need to check availability if the user just wanted to decrease the number of people
    # (e.g. a table of 4 people should accommodate 3 people)
    held = (
        modify_context["scope"]["booking"]
        if isinstance(modify_context, dict)
        else conv.state.get("booking")
    )
    booking_date_time = held.get("date_time") if isinstance(held, dict) else None
    if conv.state.get("cca_intent") == "modify" and booking_date_time:
        try:
            booking_dt = dt.datetime.fromisoformat(
                booking_date_time.replace("Z", "+00:00")
            )
            if booking_dt.tzinfo:
                booking_dt = booking_dt.replace(tzinfo=None)
            booking_party_size = int(held.get("party_size", 0))
            if datetime_obj == booking_dt and party_size_int < booking_party_size:
                conv.log.info("No need to call the API to check availability")
                return create_normal_result(
                    f"There is a table available at {datetime_obj.strftime('%Y-%m-%dT%H:%M')}. "
                    f"{MODIFY_READBACK_NEXT}"
                )
            if (
                modify_context is not None
                and adjusted_datetime == booking_dt
                and party_size_int == booking_party_size
            ):
                return create_normal_result(
                    f"The booking is already for a party of {party_size_int} at "
                    f"{adjusted_datetime.strftime('%H:%M on %Y-%m-%d')}, so that isn't a change. Tell "
                    "the caller they're already booked then, and ask what they'd like to change."
                )
        except ValueError, TypeError:
            pass

    if selected_table_type in valid_table_types:
        conv.write_metric("REQUESTED_TABLE_TYPE", selected_table_type)

    # Parse and validate experience IDs (LLM passes lists as strings like "[123, 456]")
    experience_ids_set, error_msg = parse_experience_ids(conv, selected_experience_ids)
    if error_msg:
        return create_error_result(error_msg)

    if experience_ids_set:
        conv.write_metric("EXPERIENCES_REQUESTED", write_once=True)
    # A change to an experience booking is checked for its own experience
    # (handle_check_availability names it), and can only move to that experience's times.
    experience_change = is_amend and bool(experience_ids_set)

    # Check if restaurant is closed

    if closed_prompt := handle_restaurant_closed(conv, date, time):
        return create_error_result(closed_prompt)

    booking_service = get_booking_service(conv)

    request = CheckAvailabilityRequest(
        restaurant_id=get_restaurant_id(conv),
        party_size=party_size_int,
        start_datetime=adjusted_datetime,
        table_type=selected_table_type
        if selected_table_type in valid_table_types
        else None,
        selected_experience_ids=experience_ids_set,
        online_availabilities_enabled=get_v2_availability_enabled(conv),
    )

    conv.log.info(
        "Calling booking_service.check_availability",
        restaurant_id=request.restaurant_id,
        party_size=request.party_size,
        start_datetime=request.start_datetime.isoformat(),
        table_type=request.table_type,
        selected_experience_ids=list(request.selected_experience_ids)
        if request.selected_experience_ids
        else [],
    )

    response = booking_service.check_availability(request)

    conv.log.info(
        "Received response from booking_service.check_availability",
        success=response.success,
        error_code=response.error_code.value if response.error_code else None,
        has_data=response.data is not None,
    )

    if not response.success:
        conv.log.warning(
            "Availability check failed",
            error_code=response.error_code.value if response.error_code else None,
            restaurant_id=request.restaurant_id,
            start_datetime=request.start_datetime.isoformat(),
        )
        return handle_check_availability_error_from_service(conv, response.error_code)

    if not response.data:
        return _fully_booked_result(
            conv,
            date,
            party_size,
            is_amend,
            experience_ids_set if experience_change else None,
        )

    # Only the booking's own time was free near the one asked for.
    only_booking_time = False
    booking_hold = None
    if modify_context is not None:
        if not experience_change:
            booking_hold = _booking_card_hold(
                conv, booking_service, request, response.data, held
            )
        offered = _without_booking_time(response.data, held, party_size_int)
        only_booking_time = _any_time(response.data) and not _any_time(offered)
        response.data = offered
        _record_modify_availability(
            conv,
            {**modify_context, "booking_hold": booking_hold},
            request,
            response.data,
            adjusted_datetime_str,
        )

    # Store minimal state - just the structured response and key info
    conv.state.availability_data = response.data
    conv.state.availability_party_size = party_size_int
    conv.state.requested_datetime = adjusted_datetime_str

    # Check if there's any actual availability
    has_availability = _any_time(response.data)

    # Write metrics based on availability
    if response.data.exact_availability:
        conv.write_metric(
            "AMEND_REQUESTED_TIME_AVAILABLE" if is_amend else "REQUESTED_SLOT_AVAILABLE"
        )
    elif response.data.closest_availabilities:
        conv.write_metric(
            "AMEND_SUGGESTED_CLOSEST_AVAILABLE_TIME"
            if is_amend
            else "SUGGESTED_CLOSEST_AVAILABLE_TIME"
        )
    else:
        conv.write_metric(
            "AMEND_FULLY_BOOKED" if is_amend else "FULLY_BOOKED_ALT_SUGGESTED"
        )

    # Stale experiences from a previous check would otherwise describe this new time.
    conv.state.pop("experience_availability", None)

    shown = response.data
    if booking_hold:
        # The booking's own hold is named as that, not as card details to give.
        shown = response.data.model_copy(deep=True)
        for _, entry in _entries(shown, adjusted_datetime):
            policy = entry.cancellation_policies.get("default")
            if (
                entry.type == "Standard"
                and policy
                and _modify_plain(policy) == booking_hold
            ):
                policy.type = BOOKING_HOLD
    if experience_change:
        shown = _own_experience_times(response.data, next(iter(experience_ids_set)))
        if not (shown.exact_availability or shown.closest_availabilities):
            return _experience_not_available_result(
                conv,
                next(iter(experience_ids_set)),
                date,
                time,
                party_size,
                has_availability or only_booking_time,
            )

    if only_booking_time:
        return _only_booking_time_result(date, time, party_size)
    if not has_availability:
        return _fully_booked_result(conv, date, party_size, is_amend)

    # Check for experience availability at all times if experiences are enabled
    # This builds comprehensive experience data for format_availability_for_llm
    # We check for ALL experiences, even when a specific experience is requested.
    # Not for a change to an experience booking, which can't move to another experience.
    if (
        not experience_change
        and conv.state.get("include_experiences", False)
        and conv.state.get("active_experiences")
    ):
        # Helper to check if standard booking is available in an availability object
        def has_standard_in_availability(avail):
            return any(
                slot_key in NON_EXPERIENCE_SLOT_KEYS
                for area_dict in avail.dining_area_to_table_types.values()
                for slot_key in area_dict
            )

        # Helper to get experiences available at a specific time
        def get_experiences_at_time(dt_str, req_dt_str=None):
            exps = {}
            if conv.state.active_experiences:
                for _exp_id in conv.state.active_experiences:
                    exp_avail = get_availability_at_time(
                        response.data, dt_str, None, _exp_id, req_dt_str
                    )
                    if exp_avail:
                        exps[_exp_id] = conv.state.active_experiences[_exp_id]
            return exps

        # Check exact time
        experiences_at_exact_time = {}
        standard_at_exact_time = False
        if response.data.exact_availability:
            experiences_at_exact_time = get_experiences_at_time(
                adjusted_datetime_str, adjusted_datetime_str
            )
            # A requested experience is the exact match; a standard table at the same
            # time is then filed with the other availability.
            standard_at_exact_time = any(
                has_standard_in_availability(avail)
                for avail in _availabilities_at_time(
                    response.data, adjusted_datetime_str, adjusted_datetime_str
                )
            )

        # Check all alternative times for experiences
        alternatives = [
            *response.data.closest_availabilities.items(),
            *response.data.other_availabilities.items(),
        ]
        experiences_at_alternatives = {}  # Maps time string -> dict of experiences
        for time_dt, _availabilities in alternatives:
            alt_dt_str = time_dt.strftime("%Y-%m-%dT%H:%M")
            exps = get_experiences_at_time(alt_dt_str, None)
            if exps:
                experiences_at_alternatives[alt_dt_str] = exps

        # Check if standard is available anywhere (for scenarios 3/5)
        standard_anywhere = standard_at_exact_time or any(
            has_standard_in_availability(avail)
            for _time_dt, availabilities in alternatives
            for avail in availabilities
        )

        # Combine all experiences for metrics
        all_experiences = dict(experiences_at_exact_time)
        for exps in experiences_at_alternatives.values():
            all_experiences.update(exps)

        # Only set experience_availability and write metrics if there are actual experiences
        if all_experiences:
            conv.write_metric("EXPERIENCES_AVAILABLE_TO_OFFER", write_once=True)
            if len(all_experiences) == 1:
                conv.write_metric("SINGLE_EXPERIENCE_AVAILABLE", write_once=True)
            else:
                conv.write_metric("MULTIPLE_EXPERIENCES_AVAILABLE", write_once=True)

            # Store comprehensive experience data for formatting (only if experiences found)
            conv.state.experience_availability = {
                "at_exact_time": experiences_at_exact_time,
                "at_alternatives": experiences_at_alternatives,
                "standard_at_exact_time": standard_at_exact_time,
                "standard_anywhere": standard_anywhere,
                "all_experiences": all_experiences,
            }

    # Format availability for LLM (includes experience info if available)
    availability_summary = format_availability_for_llm(shown, adjusted_datetime, conv)

    # The caller hears which restaurant the times are at when it isn't the one they rang.
    where = "Availability information"
    if conv.state.get("cross_sell_asked_site") and not is_amend:
        here = site_display_name(conv, conv.variant_name)
        where = f"Availability at {here} (name it when you give the times)"

    # Return formatted availability information for LLM
    experience_note = ""
    exp_data = conv.state.get("experience_availability")
    if exp_data and exp_data.get("all_experiences"):
        # Only prompt to present experiences if they're available at the exact requested time
        experiences_at_exact = exp_data.get("at_exact_time", {})
        if is_amend:
            experience_note = "\n\nIMPORTANT: An existing booking cannot be changed to an experience. Do not offer the experiences above; only offer times with standard availability."
        elif experiences_at_exact:
            experience_note = "\n\nIMPORTANT: Experiences are available at the exact requested time. Present these available experience options to the user."
            if exp_data.get("standard_at_exact_time"):
                experience_note += " An ordinary table is also available at that time; let the user choose."
            elif exp_data.get("standard_anywhere"):
                experience_note += " Ordinary tables are available only at the other times explicitly listed above."
            else:
                experience_note += " This lookup found no ordinary table. Do not offer one without a new successful lookup."
        # If experiences are only at alternatives, don't add a note - let the availability data speak for itself
    if experience_change:
        experience_note = "\n\nIMPORTANT: " + _experience_change_note(
            conv, next(iter(experience_ids_set))
        )

    # handle_select_booking_slot only exists in make_booking; a change to an existing booking
    # is saved with handle_modify_booking.
    next_step = (
        "Once they pick a time, call handle_modify_booking with the booking ID, the new details "
        '("KEEP" for anything not changing) and caller_confirmed=false. Its readback is the '
        "confirmation question, so do not ask your own first."
        if is_amend
        else "Once they pick a slot, call handle_select_booking_slot."
    )
    return create_normal_result(
        f"{where}:\n{availability_summary}{experience_note}{short_notice_note(conv)}\n\nPresent this information to the user naturally and help them choose a time. {next_step}",
        outcome="availability_found",
    )


def over_max_party_result(conv, party_size_int, max_party):
    """A new table over the site's limit: the restaurant handoff, or an event inquiry."""
    handoff = over_max_party_handoff(conv)
    if handoff is not None:
        return create_transfer_result(handoff)
    return large_party_inquiry_result(conv, party_size_int, max_party)


def over_max_party_handoff(conv):
    """The restaurant handoff for a new table over the site's limit; None at an inquiry site."""
    try:
        service = get_large_party_service(conv)
    except ValueError as e:
        # An email site with no recipient anywhere can't send the inquiry.
        conv.log.error(
            "Failed to create large party service, falling back to handoff",
            error=str(e),
        )
        service = RestaurantHandoffLargePartyService(conv)
    # Transfer to host if handoff is enabled — transfer_call_custom_number
    # writes LARGE_PARTY_COVERS
    if isinstance(service, RestaurantHandoffLargePartyService):
        return service.do_handoff()
    return None


def large_party_inquiry_result(conv, party_size_int, max_party):
    """A new table over the site's limit, at a site that takes event inquiries."""
    conv.write_metric("LARGE_PARTY_COVERS", party_size_int)
    conv.write_metric("LARGE_PARTY_INQUIRY_INITIATED")
    return create_normal_result(
        f"Party size {party_size_int} is more than you can book directly. Tell the caller "
        f"the largest party you can book is {max_party}. This is an event INQUIRY, not a booking. "
        "Collect the guest's name, phone number, event date, event time, and a "
        "short description of the event, then call handle_submit_large_party_inquiry. "
        "Do NOT use words like booked, reserved, or confirmed.",
        outcome="large_party_required",
    )


def _reset_cross_sell(conv):
    """Every new check runs at the restaurant the caller rang, or the sister they asked for, with
    a fresh sister-site search."""
    # Decline state belongs to the previous check, even when no cross-sell ran.
    for key in (
        "alternatives_declined_utterance",
        "alternatives_advanced_prompt",
        "alternatives_rejected",
    ):
        conv.state.pop(key, None)
    if not conv.state.get("cross_sell_original_variant"):
        return
    # Already at the sister they asked for: what they've given there still counts.
    if conv.state.get("cross_sell_asked_site") == conv.variant_name:
        return
    _switch_back_to_original(conv)
    for key in (
        "cross_sell_original_variant",
        "cross_sell_checked_sites",
        "cross_sell_history",
    ):
        conv.state.pop(key, None)


def _fully_booked_result(conv, date, party_size, is_amend: bool, experience_ids=None):
    conv.write_metric("AMEND_FULLY_BOOKED" if is_amend else "FULLY_BOOKED")
    # A modify stays at the booking's own restaurant; a sister site can't take it.
    cross_sell = (
        {"step": None, "prompt": None}
        if is_amend
        else handle_cross_sell_or_fully_booked(conv, reason="is fully booked")
    )
    if cross_sell.get("prompt"):
        # A sister site's offer comes with its times to choose from; every site full has none.
        offered = cross_sell.get("step") == SISTER_RESTAURANT_STEP
        return create_normal_result(
            cross_sell["prompt"], outcome="availability_found" if offered else None
        )

    if conv.state.get("cross_sell_asked_site") and not is_amend:
        here = site_display_name(conv, conv.variant_name)
        original = site_display_name(conv, conv.state.cross_sell_original_variant)
        return create_normal_result(
            f"There is NO availability at {here} for a party of {party_size} at any time on "
            f"{date}; only {here} was checked. Tell the caller, and ask if they'd like another day "
            f"there or a table at {original} instead. Then call handle_check_availability again "
            "with the restaurant they choose."
        )

    return create_normal_result(
        f"There is NO availability for a party of {party_size} at any time on {date}. "
        f"You checked the entire day for this specific party size — that does not mean other "
        f"party sizes are unavailable. Tell the caller clearly that you checked the whole day "
        f"and there's no availability for a group of {party_size} on that date. Then ask if "
        f"they'd like to try a different day. If they give a new date "
        f"or party size, call handle_check_availability again."
        + (
            f" {_experience_change_note(conv, next(iter(experience_ids)))}"
            if experience_ids
            else ""
        )
    )


def _any_time(payload):
    return bool(
        payload.exact_availability
        or payload.closest_availabilities
        or payload.other_availabilities
    )


def _without_booking_time(payload, booking, party_size):
    """A change's results without the time the booking already has, for the same party size.

    That time is the booking as it stands, not something to move to. With a new party size it
    stays (keeping the time and changing the size is a real option).
    """
    try:
        current = dt.datetime.fromisoformat(str(booking["date_time"])).replace(
            tzinfo=None
        )
        if int(booking["party_size"]) != party_size:
            return payload
    except (KeyError, TypeError, ValueError):
        return payload
    return payload.model_copy(
        update={
            "closest_availabilities": {
                when: entries
                for when, entries in payload.closest_availabilities.items()
                if when != current
            },
            "other_availabilities": {
                when: entries
                for when, entries in payload.other_availabilities.items()
                if when != current
            },
            "closest_available_times": [
                when for when in payload.closest_available_times if when != current
            ],
        }
    )


def _only_booking_time_result(date, time, party_size):
    return create_normal_result(
        f"There's no other time free for a party of {party_size} around {time} on {date}. Tell "
        "the caller, then ask whether a different date or time would work, or whether they would "
        "like to keep their booking as it is. If they give a new date, time or party size, call "
        "handle_check_availability again."
    )


def _own_experience_times(payload, experience_id):
    """The times a change to an experience booking can move to, with that experience's terms.

    The check named the booking's experience, so its times are the exact and closest matches;
    standard tables and other experiences are filed with the other availabilities and left out.
    Each time keeps only the payment terms a change is held to (see _experience_policy).
    """

    def own_terms(entry):
        policy = _experience_policy(entry.cancellation_policies, experience_id)
        policies = {str(experience_id): policy} if policy is not None else {}
        return entry.model_copy(update={"cancellation_policies": policies})

    return payload.model_copy(
        update={
            "exact_availability": own_terms(payload.exact_availability)
            if payload.exact_availability
            else None,
            "closest_availabilities": {
                when: [own_terms(entry) for entry in entries]
                for when, entries in payload.closest_availabilities.items()
            },
            "other_availabilities": {},
        }
    )


def _experience_change_note(conv, experience_id):
    experience = get_booking_experience(conv, {"experience_id": experience_id}) or {}
    return (
        f'This booking is for the "{experience.get("name")}" experience and stays that experience '
        "with its seating: only offer times when it is available, and don't describe seating. A new "
        "time that takes a deposit, prepayment or card details is changed by the restaurant team. "
        "If the caller would rather have a standard table or a different experience, call "
        "transfer_call."
    )


def _experience_not_available_result(
    conv, experience_id, date, time, party_size, others_free: bool
):
    """No time for the booking's experience: the check found nothing, or only other tables."""
    conv.write_metric("AMEND_FULLY_BOOKED")
    # With other tables free near the time, OpenTable's search didn't go on to the whole day.
    where = f"around {time} on {date}" if others_free else f"at any time on {date}"
    return create_normal_result(
        f"The booking's experience isn't available for a party of {party_size} {where}. Tell the "
        "caller, then ask whether a different date or time would work, or whether they would "
        "like to keep their booking as it is. If they give a new date, time or party size, call "
        f"handle_check_availability again. {_experience_change_note(conv, experience_id)}"
    )


# A change lookup is evidence, not write authority. These receipts are issued
# only from the successful provider result below and contain no model booleans.
_MODIFY_RECEIPT_SECONDS = 300


def _modify_plain(value):
    if hasattr(value, "model_dump"):
        return _modify_plain(value.model_dump(mode="python"))
    if isinstance(value, dict):
        return {str(_modify_plain(k)): _modify_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_modify_plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(
            (_modify_plain(v) for v in value),
            key=lambda v: json.dumps(v, sort_keys=True),
        )
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return value


def _modify_scope(conv, booking):
    return json.loads(
        json.dumps(
            {
                "booking": booking,
                "lookup_booking": (conv.state.get("bookings") or {}).get(
                    booking.get("reservation_id")
                )
                if isinstance(conv.state.get("bookings"), dict)
                and isinstance(booking, dict)
                else None,
                "provider": asdict(resolve_conversation_provider(conv)),
                "caller_source": _digest(
                    [conv.id, conv.account_id, conv.project_id, conv.caller_number]
                ),
                "location": conv.variant_name,
                "variant": dict(conv.variants[conv.variant_name]),
                "rid": get_restaurant_id(conv),
                "env": conv.env,
                "constraints": {
                    "caller_refused_payment": conv.state.get("caller_refused_payment"),
                    "payment_refusal_source": conv.state.get("payment_refusal_source"),
                },
            }
        )
    )


def _modify_error(message):
    return create_error_result(
        "NOT CHANGED: " + message, reason="modify_availability_required"
    )


def begin_modify_availability(conv, booking):
    conv.state.restaurant_modify_availability = None
    conv.state.restaurant_modify_write_authorization = None
    conv.state.restaurant_write_proposal = None
    generation = conv.state.get("restaurant_modify_search_generation")
    generation = generation + 1 if type(generation) is int and generation >= 0 else 1
    conv.state.restaurant_modify_search_generation = generation
    if not isinstance(booking, dict) or not booking.get("reservation_id"):
        return None, _modify_error(
            "Select a loaded reservation before checking a change."
        )
    try:
        scope = _modify_scope(conv, booking)
    except (ValueError, TypeError, KeyError, RuntimeError):
        return None, _modify_error(
            "The booking system is unavailable, so availability for this change couldn't be checked."
        )
    return {
        "generation": generation,
        "scope": scope,
        "issued_at": time.time(),
    }, None


def _record_modify_availability(conv, context, request, payload, exact_datetime):
    """Called only with this invocation's successful typed service response."""
    booking = resolve_booking(conv, context["scope"]["booking"]["reservation_id"])
    if (
        conv.state.get("restaurant_modify_search_generation") != context["generation"]
        or _modify_scope(conv, booking) != context["scope"]
    ):
        return
    slots = {}
    if payload.exact_availability:
        slots[exact_datetime] = [_modify_plain(payload.exact_availability)]
    for group in (payload.closest_availabilities, payload.other_availabilities):
        for when, entries in group.items():
            key = when.strftime("%Y-%m-%dT%H:%M")
            slots.setdefault(key, []).extend(_modify_plain(entry) for entry in entries)
    conv.state.restaurant_modify_availability = {
        **context,
        "query": _modify_plain(request),
        "slots": slots,
    }


def _modify_seating(booking):
    table = booking.get("table_type") or "default"
    return "default" if table == "standard" else table


def _experience_policy(policies, experience_id):
    """An experience slot's payment terms: its own, else the slot's default, else None."""
    return policies.get(str(experience_id)) or policies.get("default")


def _experience_selection(entries, experience_id, refuse_payment):
    """Select the booking's own experience at a time, whatever its seating.

    The PUT names the experience and no table type, so the booking keeps its experience and
    seating. OpenTable lists an experience once per table type or dining area, so the
    selection is the experience and its terms, not one of those entries. A time with payment
    terms is selected too, so the change goes to the restaurant team (modify_request_context);
    unknown terms stay unknown, never free.
    """
    choices = {}
    for slot in entries:
        areas = slot.get("dining_area_to_table_types") or {}
        if not any(
            _matches_slot_key(key, experience_id)
            for area in areas.values()
            for key in area
        ):
            continue
        policy = _experience_policy(
            slot.get("cancellation_policies") or {}, experience_id
        )
        if refuse_payment is True and policy is None:
            continue
        selection = {
            "table_type": None,
            "experience_id": experience_id,
            "policy": policy,
        }
        choices[json.dumps(selection, sort_keys=True)] = selection
    return next(iter(choices.values())) if len(choices) == 1 else None


def _entries(payload, exact_datetime):
    """(time, entry) for everything a check found."""
    if payload.exact_availability:
        yield exact_datetime, payload.exact_availability
    for group in (payload.closest_availabilities, payload.other_availabilities):
        for when, entries in group.items():
            for entry in entries:
                yield when, entry


def _ordinary_terms(payload, exact_datetime):
    """Each time's payment terms for an ordinary table, or None: OpenTable sends one per time,
    whatever the seating."""
    return {
        when: _modify_plain(entry.cancellation_policies.get("default"))
        for when, entry in _entries(payload, exact_datetime)
        if entry.type == "Standard"
    }


def _terms_around(terms, own):
    """The terms at the booking's own time or, when the booking itself hides that time, at the
    nearest times before and after it, within an hour. [] when they can't be told."""
    if own in terms:
        return [terms[own]]
    hour = dt.timedelta(hours=1)
    before = [when for when in terms if own - hour <= when < own]
    after = [when for when in terms if own < when <= own + hour]
    return [terms[max(before)], terms[min(after)]] if before and after else []


def _booking_card_hold(conv, booking_service, request, payload, booking):
    """The card hold a standard booking already has and would keep, or None when there's none
    or it can't be told.

    A booking lookup returns no payment terms, so they are read from the availability at the
    booking's own time and party size. Only asked for when a time found takes a card hold.
    """

    def is_hold(policy):
        return bool(policy) and policy["type"] == "Hold"

    terms = _ordinary_terms(payload, request.start_datetime)
    if not any(is_hold(policy) for policy in terms.values()):
        return None
    try:
        own = dt.datetime.fromisoformat(str(booking["date_time"])).replace(tzinfo=None)
        # Terms can depend on the party size, so another size's times say nothing about these.
        size = int(booking["party_size"])
        around = _terms_around(terms, own) if size == request.party_size else []
        if not around:
            # A booking about to start is searched from the next bookable time, not its own.
            searched = get_nearest_possible_booking_time(conv, own)
            response = booking_service.check_availability(
                request.model_copy(
                    update={"party_size": size, "start_datetime": searched}
                )
            )
            if response.success and response.data:
                around = _terms_around(_ordinary_terms(response.data, searched), own)
    except Exception as e:
        conv.log.warning(
            "Booking's card hold could not be read",
            error_class=type(e).__name__,
            error=str(e),
        )
        return None
    if not around or not is_hold(around[0]) or around[0] != around[-1]:
        return None
    # The amount can be per guest, so more people on one isn't the hold the caller agreed to.
    if around[0].get("amount") and request.party_size > size:
        return None
    return around[0]


def _modify_selection(entries, booking, refuse_payment):
    """Select an ordinary slot matching retained seating, without inventing terms.

    A time with payment terms is selected too, so the change is made or refused on them
    (modify_request_context); absence of policy is retained as unknown, never free.
    An experience booking keeps its own experience (_experience_selection).
    """
    if booking.get("experience_id"):
        try:
            experience_id = int(_whole(booking["experience_id"]))
        except (TypeError, ValueError):
            return None
        return _experience_selection(entries, experience_id, refuse_payment)
    table = _modify_seating(booking)
    if table not in valid_table_types:
        return None
    choices = {}
    for slot in entries:
        areas = slot.get("dining_area_to_table_types") or {}
        if not any(
            _matches_slot_key(key, None) and table in tables
            for area in areas.values()
            for key, tables in area.items()
        ):
            continue
        policies = slot.get("cancellation_policies") or {}
        policy = policies.get("default")
        if policy is None and any(_matches_slot_key(k, None) for k in policies):
            policy = next(v for k, v in policies.items() if _matches_slot_key(k, None))
        if refuse_payment is True and policy is None:
            continue
        selection = {
            "table_type": table,
            "experience_id": None,
            "policy": policy,
        }
        choices[json.dumps(selection, sort_keys=True)] = selection
    # Distinct options at the same time must not be silently selected by code.
    return next(iter(choices.values())) if len(choices) == 1 else None


def modify_request_context(conv, booking, new_partysize, new_time, new_date, notes):
    """Resolve exact effective changes, including KEEP, and the current lookup evidence."""
    if not isinstance(booking, dict) or not booking.get("reservation_id"):
        return None, _modify_error("A loaded reservation is required.")
    try:
        old = dt.datetime.fromisoformat(booking["date_time"])
        day = old.date() if new_date == "KEEP" else dt.date.fromisoformat(new_date)
        clock = old.time() if new_time == "KEEP" else dt.time.fromisoformat(new_time)
        if clock.tzinfo is not None or clock.second or clock.microsecond:
            raise ValueError("A local minute-precision time is required")
        when = dt.datetime.combine(day, clock).strftime("%Y-%m-%dT%H:%M")
        size = booking["party_size"] if new_partysize == "KEEP" else int(new_partysize)
        if (
            type(size) is not int
            or size < 1
            or (new_partysize != "KEEP" and str(size) != str(new_partysize))
        ):
            raise ValueError("Invalid party size")
        scope = _modify_scope(conv, booking)
    except (ValueError, TypeError, KeyError, RuntimeError):
        return None, _modify_error(
            "The booking or the requested date, time or party size is incomplete or invalid."
        )
    target = {"datetime": when, "party_size": size}
    # Fewer people at the same time fits the table already held, so it needs no new capacity.
    changed = when != old.strftime("%Y-%m-%dT%H:%M") or size > booking["party_size"]
    context = {
        "scope": scope,
        "target": target,
        "notes": notes,
        "capacity_changed": changed,
        # What the PUT names for an experience booking, so the yes covers its version too,
        # and the experience the read-back names.
        "experience": experience_on_change(conv, booking, when, size),
        "experience_name": (get_booking_experience(conv, booking) or {}).get("name"),
    }
    if not changed:
        return {**context, "lookup": None, "selection": None}, None
    receipt = conv.state.get("restaurant_modify_availability")
    if not isinstance(receipt, dict):
        return None, _modify_error(
            "Call handle_check_availability for this reservation and requested change first."
        )
    issued = receipt.get("issued_at")
    checked = receipt.get("query", {}).get("party_size")
    stale = (
        receipt.get("scope") != scope
        or receipt.get("generation")
        != conv.state.get("restaurant_modify_search_generation")
        or type(issued) not in (float, int)
        or not 0 <= time.time() - issued <= _MODIFY_RECEIPT_SECONDS
    )
    if not stale and checked != size and checked == booking["party_size"]:
        # Retrying with the size that was checked is right only when it's the booking's own.
        return None, _modify_error(
            f"the times were checked for a party of {checked}, not {size} ({checked} is the "
            "booking's party size). If the caller hasn't asked to change the party size, call "
            'handle_modify_booking again with new_partysize "KEEP". If they have, call '
            "handle_check_availability with the new party size first."
        )
    if stale or checked != size:
        return None, _modify_error(
            "The previous change lookup is stale or belongs to different details. Check the exact change again."
        )
    selection = _modify_selection(
        receipt.get("slots", {}).get(when, []),
        booking,
        scope["constraints"]["caller_refused_payment"],
    )
    if selection is None:
        return None, _modify_error(
            "The latest check didn't offer that exact time with the same seating. Check another time, or use the restaurant team for payment or experience changes."
        )
    policy = selection["policy"] or {"type": "None"}
    if policy["type"] != "None" and (
        policy != receipt.get("booking_hold")
        or scope["constraints"]["caller_refused_payment"] is True
    ):
        # The new time has payment terms (a deposit, prepayment, card hold or fee) the change
        # can't take on, so the restaurant team makes it.
        if selection["experience_id"]:
            return None, create_transfer_result(
                transfer_call(conv, "update_experience_booking")
            )
        return None, _modify_error(
            "That time is free, but it takes a deposit, prepayment or card details, so only the "
            "restaurant team can move the booking to it. Tell the caller that, and offer to put "
            "them through or to check another time."
        )
    return {**context, "lookup": receipt, "selection": selection}, None


def arm_modify_write(conv, context):
    """Called only after confirmation_gate used up the read-back for this exact change."""
    conv.state.restaurant_modify_write_authorization = {"context": context}


def consume_and_revalidate_modify(
    conv, booking, new_partysize, new_time, new_date, notes
):
    """Take one use before final read and PUT; never retry from a stale assent."""
    authorization = conv.state.get("restaurant_modify_write_authorization")
    conv.state.restaurant_modify_write_authorization = None
    if not isinstance(authorization, dict):
        return _modify_error(
            "The caller hasn't confirmed this exact change yet. Read it back and ask them to confirm."
        )
    context, error = modify_request_context(
        conv, booking, new_partysize, new_time, new_date, notes
    )
    if error or context != authorization.get("context"):
        return error or _modify_error(
            "The confirmed change details no longer match. Check and confirm them again."
        )
    if not context["capacity_changed"]:
        return None
    target = context["target"]
    table = context["selection"]["table_type"]
    experience_id = context["selection"]["experience_id"]
    try:
        before = _modify_scope(conv, booking)
        target_time = dt.datetime.fromisoformat(target["datetime"])
        if get_nearest_possible_booking_time(conv, target_time) != target_time:
            raise ValueError("The exact slot is no longer bookable")
        request = CheckAvailabilityRequest(
            restaurant_id=get_restaurant_id(conv),
            party_size=target["party_size"],
            start_datetime=dt.datetime.fromisoformat(target["datetime"]),
            table_type=table,
            selected_experience_ids={experience_id} if experience_id else set(),
            online_availabilities_enabled=get_v2_availability_enabled(conv),
        )
        response = get_booking_service(conv).check_availability(request)
        if not response.success or response.data is None:
            raise ValueError("Availability recheck failed")

        entries = [
            _modify_plain(entry)
            for entry in _availabilities_at_time(
                response.data, target["datetime"], target["datetime"]
            )
        ]
        selected = _modify_selection(
            entries, booking, before["constraints"]["caller_refused_payment"]
        )
        if selected != context["selection"] or _modify_scope(conv, booking) != before:
            raise ValueError("Availability or constraints changed")
    except Exception as e:
        conv.log.warning(
            "Modify slot recheck failed", error_class=type(e).__name__, error=str(e)
        )
        conv.state.restaurant_modify_availability = None
        return _modify_error(
            "The selected slot or its conditions could not be revalidated. Nothing changed; obtain a fresh lookup and confirmation."
        )
    return None
