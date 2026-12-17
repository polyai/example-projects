"""The cars on the lot and the visit calendar's fixed rules.

The deposit, the hold and how far ahead visits can be booked are business rules the dealership
confirms: they are `policy_*` attributes, read in functions/policy.py.
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv

# Test drives and trade-in appraisals: on the hour and half hour, from an hour from now up to
# policy_booking_horizon_days ahead, the last one starting an hour before the dealership closes.
VISIT_STEP_MINUTES = 30
VISIT_LEAD_MINUTES = 60
VISIT_LAST_START_BEFORE_CLOSE = 60
TYPES = ("sedan", "hatchback", "suv", "minivan", "pickup")
_DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


@func_description("[UTIL] Dealership rules and cars, not callable directly")
def cars(conv: Conversation):
    return "Dealership rules module."


def digits(value) -> str:
    """The stock number's digits as the model passed them; '' if it has letters in it."""
    text = str(value or "").strip()
    text = text.removesuffix(".0")
    return idnv.digits_of(text)


def find(conv, stock_number) -> dict | None:
    stock = digits(stock_number)
    if not stock:
        return None
    return next((c for c in api_client.inventory(conv) if c["stock"] == stock), None)


def type_key(value) -> str:
    """One of TYPES (case-insensitive exact match); '' for anything else."""
    text = str(value or "").strip().lower()
    return text if text in TYPES else ""


def to_int(value) -> int:
    try:
        return int(float(str(value).replace(",", "").replace("$", "").strip()))
    except (ValueError, TypeError):
        return 0


def say_stock(car: dict) -> str:
    """'stock two four five two', digit by digit."""
    return "stock " + " ".join(_DIGITS[int(d)] for d in car["stock"])


def label(car: dict) -> str:
    """'the 2022 white midsize hybrid sedan'."""
    return f"the {car['year']} {car['color']} {car['desc']}"


def describe(car: dict) -> str:
    """'stock two four five two, the 2022 white midsize hybrid sedan, 33,000 miles, $22,500'."""
    return f"{say_stock(car)}, {label(car)}, {car['miles']:,} miles, ${car['price']:,}"


def alternatives(conv, car: dict) -> list[dict]:
    """Up to two available cars of the same type, cheapest first."""
    same = [
        c
        for c in api_client.inventory(conv)
        if c["type"] == car["type"] and c["status"] == "available"
    ]
    return sorted(same, key=lambda c: c["price"])[:2]


def not_available(conv, car: dict) -> str:
    """What to say when the car can't be test-driven or held, and the alternatives."""
    status = (
        "has a sale pending"
        if car["status"] == "sale pending"
        else f"is {car['status']}"
    )
    out = f"Tell the caller: '{say_stock(car).capitalize()} {status}, so it can't be test-driven or held.'"
    alts = alternatives(conv, car)
    if alts:
        out += (
            " Then offer the alternative by its stock number: "
            + "; ".join(describe(c) for c in alts)
            + "."
        )
    return out


def mark_heard(conv, stocks: list[str]) -> None:
    """The cars a search has described on this call (so a booking needn't search again)."""
    heard = list(conv.state.heard_cars or [])
    conv.state.heard_cars = heard + [x for x in stocks if x not in heard]


def heard(conv, stock: str) -> bool:
    return stock in (conv.state.heard_cars or [])
