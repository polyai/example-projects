import datetime as dt

from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.alternative_rejected import (
    ALREADY_HANDLED,
    alternative_rejected,
    declined_line,
)
from functions.booking_service import CheckAvailabilityPayload
from functions.cross_sell_utils import site_display_name
from functions.make_booking_utils import (
    _matches_slot_key,
    format_availability_for_llm,
    get_cancellation_policy_from_availability,
)


@func_description(
    "Record refusal of disclosed payment; retain for alternatives. Never authorizes booking or transfer."
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=5,
    delay_responses=[
        ("$delay_control_availability_1", 4),
        ("$delay_control_availability_2", 3),
        ("$delay_control_availability_3", 3),
    ],
)
def payment_requirement_refused(conv: Conversation, flow: Flow):
    conv.state.caller_refused_payment = True
    site = conv.state.get("cross_sell_offered_site") or conv.variant_name
    conv.state.payment_refusal_source = {"location": site}
    conv.state.res_token = None
    conv.state.restaurant_write_proposal = None
    options = _options_without_payment(conv)
    if options:
        return options
    result = alternative_rejected(conv, flow, f"payment at {site}")
    payment_note = "The selected option requires a payment or card condition the caller declined. No booking has been made; do not imply that a payment-required option is free. "
    if conv.state.get("alternatives_declined_utterance"):
        # Nothing else on this date: the other-day question names the payment instead.
        line = "I haven't made a booking because the available options require payment or card details you don't want to provide. Would you like me to check a different day?"
        conv.state.alternatives_declined_utterance = line
        result = declined_line(line, repeat=str(result).startswith(ALREADY_HANDLED))
    if isinstance(result, dict):
        return {**result, "content": payment_note + result.get("content", "")}
    return payment_note + result


def _options_without_payment(conv):
    """The ordinary tables already found here that list no payment terms, or None.

    OpenTable sends no terms at all for most tables that need no payment, so those times are
    offered, but never described as free.
    """
    data = conv.state.get("availability_data")
    if not isinstance(data, CheckAvailabilityPayload):
        return None

    def without_payment(availability):
        policy = availability.cancellation_policies.get("default")
        if get_cancellation_policy_from_availability(availability):
            return None
        if policy is None and availability.type != "Standard":
            return None
        areas = {}
        for area_id, choices in availability.dining_area_to_table_types.items():
            standard = {
                key: tables
                for key, tables in choices.items()
                if _matches_slot_key(key, None)
            }
            if any(standard.values()):
                areas[area_id] = standard
        if not areas:
            return None
        return availability.model_copy(
            deep=True,
            update={
                "type": "Standard",
                "experience_ids": set(),
                "cancellation_policies": {"default": policy} if policy else {},
                "dining_area_to_table_types": areas,
            },
        )

    exact = (
        without_payment(data.exact_availability) if data.exact_availability else None
    )

    def options(values):
        return {
            when: clean
            for when, values in values.items()
            if (
                clean := [
                    item
                    for value in values
                    if (item := without_payment(value)) is not None
                ]
            )
        }

    closest = options(data.closest_availabilities)
    other = options(data.other_availabilities)
    if not exact and not closest and not other:
        return None
    try:
        # The time these results were checked for: datetime_str is the slot just refused.
        requested = dt.datetime.fromisoformat(conv.state.get("requested_datetime"))
    except (TypeError, ValueError):
        return None
    if not exact:
        # After a check for an experience, a table at that time is filed with the other times.
        exact = next(iter(closest.get(requested, []) + other.get(requested, [])), None)
    filtered = CheckAvailabilityPayload(
        exact_availability=exact,
        closest_availabilities=closest,
        other_availabilities=other,
        closest_available_times=sorted(set(closest) | set(other)),
    )
    summary = format_availability_for_llm(filtered, requested, conv, standard_only=True)
    found = [exact] if exact else []
    found += [item for items in (*closest.values(), *other.values()) for item in items]
    if all(item.cancellation_policies for item in found):
        terms = "their returned policies require no deposit or card details. "
    else:
        terms = (
            "none of them lists a deposit or card requirement. Say so only if the caller asks, "
            "without promising there's nothing to pay. "
        )
    offered_site = conv.state.get("cross_sell_offered_site")
    place = (
        site_display_name(conv, offered_site)
        if offered_site
        else "the current restaurant"
    )
    return (
        "The caller declined the payment requirement. Before checking another restaurant, offer only these "
        f"standard-table options at {place}: {terms}"
        "The caller must choose an option before the usual fresh slot check and exact booking proposal; no booking is made.\n"
        + summary
    )
