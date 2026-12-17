"""Order lines, as the caller names the dishes.

TEMPLATE: there is no menu and no price here. The restaurant's menu and prices live in its
point of sale (Toast, Square, Clover), connected in functions/takeout_client.py, and its website
(SourceHub) answers menu questions. So every dish the caller names is taken as they said it,
with its size and options, and the total is confirmed at pickup: the agent never speaks a price
the business didn't set.
"""

from _gen import *  # <AUTO GENERATED>

NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]


@func_description("[UTIL] Order lines, not callable directly")
def menu(conv: Conversation):
    return "Order lines module."


def num_word(n: int) -> str:
    """How a count is said aloud (output only; nothing here reads number words)."""
    return NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else str(n)


def catering_note(most: int) -> str:
    """What to do when an order goes over the catering limit (config_utils.get_catering_items)."""
    return (
        f"More than {most} items is a catering order. Tell the caller, and offer to take a "
        "message for the manager: if yes, call start_message with topic 'catering'."
    )


def quantity_of(value, most: int) -> tuple[int | None, str]:
    """An integer count from 1 to most, the catering limit (empty is one), or (None, what to
    pass)."""
    text = str(value if value is not None else "").strip()
    if not text:
        return 1, ""
    if not text.isdigit():
        return None, (
            f"quantity must be a whole number as digits, e.g. '2', not '{text}'. Call add_item "
            "again with digits."
        )
    qty = int(text)
    if qty < 1:
        return None, "Quantity must be at least 1. Ask how many they'd like."
    if qty > most:
        return None, catering_note(most)
    return qty, ""


def build_line(item, quantity, most: int) -> tuple[dict | None, str]:
    """One order line in the caller's words, or (None, what to ask or pass). most is the
    catering limit."""
    words = " ".join(str(item or "").split())
    if not words:
        return None, "Ask what they'd like to order."
    qty, bad = quantity_of(quantity, most)
    if qty is None:
        return None, bad
    count = num_word(qty) if qty > 1 else ("an" if words[0].lower() in "aeiou" else "a")
    return {"quantity": qty, "desc": f"{count} {words}"}, ""


def item_count(lines: list[dict]) -> int:
    """Every item on the order, by quantity (two drinks are two items)."""
    return sum(int(x.get("quantity", 0)) for x in lines)


def say_items(lines: list[dict]) -> str:
    descs = [x["desc"] for x in lines]
    if len(descs) <= 1:
        return "".join(descs)
    return ", ".join(descs[:-1]) + " and " + descs[-1]
