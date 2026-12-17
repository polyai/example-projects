"""US delivery addresses: checking the parts the model passes, what's missing, and the
readback.

The model passes the address as structured parts (house number, street, unit, city, state,
ZIP code); code checks each part and never reads a free-text address.

Held in code:
- an address needs a house or building number, a street and a five-digit ZIP code; a
  missing ZIP or house number is asked for on its own and isn't a miss;
- the readback says the house number digit by digit (a round number like 100 as "one
  hundred"), unit letters spelled ("three B"), the state in full (from the ZIP when the
  caller didn't say it) and the ZIP digit by digit;
- a later answer that is only a ZIP, only a house number, or a correction to part of the
  address is merged with what the caller said before.
"""

import json
import re

from _gen import *  # <AUTO GENERATED>

FIELDS = ("number", "street", "unit", "city", "state", "zip")
# new_address keys -> fields
KEYS = {
    "house_number": "number",
    "street": "street",
    "unit": "unit",
    "city": "city",
    "state": "state",
    "zip_code": "zip",
}
EXAMPLE = (
    '{"house_number": "45", "street": "Elm Street", "unit": "apartment 3B", "city": "New York", '
    '"state": "NY", "zip_code": "10002"}'
)
STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "Washington D.C.",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "PR": "Puerto Rico",
}  # fmt: skip
# First three digits of the ZIP code -> state (USPS prefix ranges).
_ZIP3 = [
    (5, 5, "NY"), (6, 9, "PR"), (10, 27, "MA"), (28, 29, "RI"), (30, 38, "NH"), (39, 49, "ME"),
    (50, 54, "VT"), (55, 55, "MA"), (56, 59, "VT"), (60, 69, "CT"), (70, 89, "NJ"),
    (100, 149, "NY"), (150, 196, "PA"), (197, 199, "DE"), (200, 205, "DC"), (206, 219, "MD"),
    (220, 246, "VA"), (247, 268, "WV"), (270, 289, "NC"), (290, 299, "SC"), (300, 319, "GA"),
    (320, 349, "FL"), (350, 369, "AL"), (370, 385, "TN"), (386, 397, "MS"), (398, 399, "GA"),
    (400, 427, "KY"), (430, 459, "OH"), (460, 479, "IN"), (480, 499, "MI"), (500, 528, "IA"),
    (530, 549, "WI"), (550, 567, "MN"), (569, 569, "DC"), (570, 577, "SD"), (580, 588, "ND"),
    (590, 599, "MT"), (600, 629, "IL"), (630, 658, "MO"), (660, 679, "KS"), (680, 693, "NE"),
    (700, 714, "LA"), (716, 729, "AR"), (730, 749, "OK"), (750, 799, "TX"), (800, 816, "CO"),
    (820, 831, "WY"), (832, 838, "ID"), (840, 847, "UT"), (850, 865, "AZ"), (870, 884, "NM"),
    (885, 885, "TX"), (889, 898, "NV"), (900, 961, "CA"), (967, 968, "HI"), (970, 979, "OR"),
    (980, 994, "WA"), (995, 999, "AK"),
]  # fmt: skip
_DIGIT_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
_SMALL = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["_", "_", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


@func_description("[UTIL] Delivery address helpers, not callable directly")
def address(conv: Conversation):
    return "Address helpers module."


def state_from_zip(zip_code: str) -> str:
    if not re.fullmatch(r"\d{5}", zip_code or ""):
        return ""
    prefix = int(zip_code[:3])
    return next((st for lo, hi, st in _ZIP3 if lo <= prefix <= hi), "")


def check(text: str) -> tuple[dict, list[str]]:
    """The new_address parameter: a JSON object with any of the keys in KEYS. Returns (the
    fields that were given, checked, as {field: value}; what's wrong with it). Code only
    checks the values; the model works out the parts from what the caller said."""
    try:
        given = json.loads(text)
    except (TypeError, ValueError):
        return {}, [f"new_address must be a JSON object, e.g. {EXAMPLE}"]
    if not isinstance(given, dict):
        return {}, [f"new_address must be a JSON object, e.g. {EXAMPLE}"]
    unknown = sorted(set(given) - set(KEYS))
    if unknown:
        return {}, [
            f"unknown keys {', '.join(unknown)}; the keys are {', '.join(KEYS)}"
        ]
    out, problems = {}, []
    for key, value in given.items():
        value = " ".join(str(value or "").split())
        if not value:
            continue
        field = KEYS[key]
        if field == "number":
            if not re.fullmatch(r"\d+[A-Za-z]?", value):
                problems.append(
                    "house_number must be digits, with a letter if it has one ('45', '12B')"
                )
                continue
            value = value.upper()
        elif field == "state":
            if value.upper() not in STATES or len(value) != 2:
                problems.append("state must be the two-letter code ('NY')")
                continue
            value = value.upper()
        elif field == "zip":
            if not re.fullmatch(r"\d{5}", value):
                problems.append("zip_code must be five digits ('10002')")
                continue
        out[field] = value
    return out, problems


def merge(before: dict | None, given: dict) -> dict:
    """The address so far with the fields just given on top: a ZIP code or a house number on
    its own fills that part, and a correction keeps the parts it doesn't give. A new ZIP code
    without a state takes its state from the ZIP code."""
    merged = dict(before or dict.fromkeys(FIELDS, ""))
    merged.update(given)
    if given.get("zip") and not given.get("state"):
        merged["state"] = state_from_zip(given["zip"]) or merged["state"]
    return merged


def missing(addr: dict) -> str:
    """'' when the address is complete; else 'street', 'zip' or 'number'."""
    if not addr.get("street"):
        return "street"
    if not addr.get("zip"):
        return "zip"
    if not addr.get("number"):
        return "number"
    return ""


def _under_hundred(n: int) -> str:
    if n < 20:
        return _SMALL[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens] + (f"-{_SMALL[ones]}" if ones else "")


def say_number(value: str) -> str:
    """'45' -> 'four five'; '100' -> 'one hundred'; '12B' -> 'one two B'."""
    m = re.fullmatch(r"(\d+)([A-Za-z]?)", value or "")
    if not m:
        return value
    digits, letter = m.groups()
    n = int(digits)
    if not letter and n % 100 == 0 and 0 < n < 10000:
        if n % 1000 == 0:
            words = f"{_SMALL[n // 1000]} thousand"
        else:
            words = f"{_under_hundred(n // 100)} hundred"
    else:
        words = " ".join(_DIGIT_WORDS[int(d)] for d in digits)
    return words + (f" {letter.upper()}" if letter else "")


def say_unit(unit: str) -> str:
    """'apartment 3B' -> 'apartment three B'; '3B' -> 'three B'. The last word is spelled."""
    label, _, value = unit.rpartition(" ")
    spelled = " ".join(
        _DIGIT_WORDS[int(c)] if c.isdigit() else c.upper() for c in value if c.isalnum()
    )
    return f"{label} {spelled}".strip()


def say_zip(zip_code: str) -> str:
    return " ".join(_DIGIT_WORDS[int(d)] for d in zip_code)


def spoken_parts(addr: dict) -> dict:
    """The readback, part by part, as it is spoken."""
    state = STATES.get(addr.get("state") or state_from_zip(addr.get("zip", "")), "")
    street = " ".join(x for x in (say_number(addr["number"]), addr["street"]) if x)
    return {
        "street": ", ".join(
            x for x in (street, say_unit(addr["unit"]) if addr["unit"] else "") if x
        ),
        "place": ", ".join(x for x in (addr["city"], state) if x),
        "zip": say_zip(addr["zip"]) if addr["zip"] else "",
    }


def readback_fields(addr: dict) -> list[tuple[str, str]]:
    parts = spoken_parts(addr)
    return [(k, parts[k]) for k in ("street", "place", "zip")]


def spoken(addr: dict, only: list[str] | None = None) -> str:
    parts = spoken_parts(addr)
    keys = [
        k
        for k in ("street", "place", "zip")
        if parts[k] and (only is None or k in only)
    ]
    return ", ".join(parts[k] for k in keys)


def formatted(addr: dict) -> str:
    """'45 Elm Street, Apartment 3B, New York, NY 10002' for the order system."""
    state = addr.get("state") or state_from_zip(addr.get("zip", ""))
    line = " ".join(x for x in (addr["number"], addr["street"]) if x)
    unit = addr["unit"][:1].upper() + addr["unit"][1:] if addr["unit"] else ""
    tail = " ".join(x for x in (state, addr["zip"]) if x)
    return ", ".join(x for x in (line, unit, addr["city"], tail) if x)
