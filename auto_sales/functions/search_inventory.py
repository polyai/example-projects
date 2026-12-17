from _gen import *  # <AUTO GENERATED>
from functions import api_client, cars, connector_flows, dates

TAIL = (
    " Describe at most two cars, a sentence each, naming each stock number once. Say 'listed as "
    "available today'; never promise a car will still be there, and never describe its condition "
    "or history beyond this."
)


@func_description(
    "Search the dealership's inventory by stock number, or by body type and budget. Call it as soon as the caller names a car, a stock number, a kind of car or a budget."
)
@func_parameter(
    "stock_number", "The stock number's digits from the listing. Empty if not said."
)
@func_parameter(
    "body_type", "One of: sedan, hatchback, suv, minivan, pickup. Empty for any."
)
@func_parameter(
    "max_price",
    "The most they want to spend in dollars, digits only. Empty if not said.",
)
def search_inventory(
    conv: Conversation, stock_number: str, body_type: str, max_price: str
):
    conv.write_metric("PRIMARY_INTENT", "INVENTORY")
    gate = connector_flows.gate(conv, "search_inventory")
    if gate:
        return gate
    if cars.digits(stock_number):
        car = cars.find(conv, stock_number)
        if car is None:
            return (
                f"No car has stock number {cars.digits(stock_number)}. Ask the caller to check the "
                "number, or ask what kind of car and budget they have in mind, then call "
                "search_inventory again."
            )
        conv.state.last_car = car["stock"]
        cars.mark_heard(conv, [car["stock"]])
        if car["status"] != "available":
            cars.mark_heard(conv, [c["stock"] for c in cars.alternatives(conv, car)])
            return (
                f"{cars.not_available(conv, car)} Book or hold nothing for "
                f"{cars.say_stock(car)}.{TAIL}"
            )
        return (
            f"Tell the caller first: '{cars.say_stock(car).capitalize()} is listed as available "
            "today, though I can't hold it without a deposit.' It's "
            f"{cars.describe(car)}. NEXT: if the caller has already asked for a test drive, call "
            f"start_appointment with appointment_type='test_drive' and stock_number='{car['stock']}' "
            "now as well; otherwise offer one."
        )
    kind = cars.type_key(body_type)
    if not kind and not dates.blank(body_type):
        return (
            f"body_type must be one of: {', '.join(cars.TYPES)}, or empty for any. Pick the one "
            "that fits what the caller described (a truck is a pickup, a crossover an suv), or "
            "leave it empty, then call search_inventory again."
        )
    budget = cars.to_int(max_price)
    matches = [
        c
        for c in api_client.inventory(conv)
        if c["status"] == "available"
        and (not kind or c["type"] == kind)
        and (budget <= 0 or c["price"] <= budget)
    ]
    matches = sorted(matches, key=lambda c: c["price"])[:3]
    cars.mark_heard(conv, [c["stock"] for c in matches])
    if not matches:
        return (
            "No available cars match that. Ask whether they'd consider a different kind of car or "
            "budget, or offer to take a message for the sales team (call start_message)."
        )
    return (
        "Matches, cheapest first: "
        + "; ".join(cars.describe(c) for c in matches)
        + f".{TAIL} NEXT: when they pick one, offer a test drive (call start_appointment with its "
        "stock number)."
    )
