import json

from _gen import *  # <AUTO GENERATED>
from functions.make_booking_utils import check_cancellation_policy
from functions.result_helpers import create_normal_result
from functions.select_booking_slot import quoted_requirement_result


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the make_booking flow — use {{ft:handle_select_experience_prices}} inside that flow instead."
)
def select_experience_prices(conv: Conversation):
    pass


def _select_experience_prices(conv, prices_list):
    total_count = 0
    price_id_to_details = {}
    conv.state.total_price = 0
    if not conv.state.experience_price_options:
        return "No price options are loaded. Call handle_select_booking_slot for the experience with payment_accepted=false first."
    for entry in conv.state.experience_price_options:
        price_id_to_details[entry["price_id"]] = entry
    try:
        corrected_str = prices_list.replace('\\"', '"')
        selected_prices = json.loads(corrected_str)
        if not isinstance(selected_prices, list) or not all(
            isinstance(x, dict) for x in selected_prices
        ):
            return 'prices_list must be a JSON list of objects like {"price_id": 123, "count": 2}.'
        for price_selection in selected_prices:
            price_id = price_selection.get("price_id") or price_selection.get("id")
            if price_id not in price_id_to_details:
                return f"{price_selection} uses an invalid price id. Use only the price_id values that were offered."
            count = int(price_selection["count"])
            total_count += count
            conv.state.total_price += (
                price_id_to_details[price_id]["min_unit_amount"] * count
            )
            price_selection["price_id"] = price_id
    except ValueError, TypeError, KeyError:
        return 'prices_list is not valid JSON. Pass a list like [{"price_id": 123, "count": 2}].'
    if total_count != conv.state.party_size:
        return (
            f"The count for each price ({total_count}) does not add up to the party size "
            f"({conv.state.party_size}). Ask the user again and retry."
        )
    conv.state.party_size_per_price_type = []
    for price in selected_prices:
        conv.state.party_size_per_price_type.append(
            {"id": price["price_id"], "count": price["count"]}
        )
    availability_data = conv.state.get("availability_data")
    policy_result = check_cancellation_policy(
        conv,
        conv.state.datetime_str,
        conv.state.experience_id,
        date=conv.state.date,
        time=conv.state.time,
        party_size=conv.state.party_size,
        availability_data=availability_data,
    )
    if isinstance(policy_result, dict):
        outcome = policy_result.get("outcome")
        message = policy_result.get("message") or ""
        if outcome in ["deposit_required", "card_hold_required", "prepayment_required"]:
            return quoted_requirement_result(message)
        if outcome == "slot_locked":
            return create_normal_result(
                f"{message}\n\n"
                "The slot is held but the booking is not complete. Next call collect_name to "
                "collect the customer's name. Do not tell them the booking is confirmed yet.",
                outcome="slot_locked",
            )
    return policy_result
