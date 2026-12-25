import datetime as dt

from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.alternative_rejected import (
    ALREADY_HANDLED,
    alternative_rejected,
    declined_line,
)
from functions.booking_service import CheckAvailabilityPayload
from functions.make_booking_utils import format_availability_for_llm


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
    free_options = _free_standard_options(conv)
    if free_options:
        return free_options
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


def _free_standard_options(conv):
    data = conv.state.get("availability_data")
    if not isinstance(data, CheckAvailabilityPayload):
        return None

    def free(availability):
        policy = availability.cancellation_policies.get("default")
        if not policy or policy.type != "None":
            return None
        areas = {
            name: {"default": choices["default"]}
            for name, choices in availability.dining_area_to_table_types.items()
            if choices.get("default")
        }
        if not areas:
            return None
        return availability.model_copy(
            deep=True,
            update={
                "type": "Standard",
                "experience_ids": set(),
                "cancellation_policies": {"default": policy},
                "dining_area_to_table_types": areas,
            },
        )

    exact = free(data.exact_availability) if data.exact_availability else None

    def options(values):
        return {
            when: clean
            for when, values in values.items()
            if (
                clean := [item for value in values if (item := free(value)) is not None]
            )
        }

    closest = options(data.closest_availabilities)
    other = options(data.other_availabilities)
    if not exact and not closest and not other:
        return None
    try:
        requested = dt.datetime.fromisoformat(
            conv.state.get("datetime_str") or conv.state.get("requested_datetime")
        )
    except (TypeError, ValueError):
        return None
    filtered = CheckAvailabilityPayload(
        exact_availability=exact,
        closest_availabilities=closest,
        other_availabilities=other,
        closest_available_times=sorted(set(closest) | set(other)),
    )
    summary = format_availability_for_llm(filtered, requested, conv)
    return (
        "The caller declined the payment requirement. Before checking another restaurant, offer only these "
        "standard-table options at the current restaurant: their returned policies require no deposit or card details. "
        "The caller must choose an option before the usual fresh slot check and exact booking proposal; no booking is made.\n"
        + summary
    )
