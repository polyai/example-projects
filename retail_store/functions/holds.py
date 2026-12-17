"""Stock answers and the hold rules, shared by check_stock, start_hold and place_hold.

- What the caller hears about stock: "in stock" for 4 or more (no exact count), "only N
  left", or out of stock with the next delivery.
- Holds: 1 to policy_max_hold_quantity of one item, never more than the store has, never on a
  service (a hold is for stock); held until closing on the policy_hold_days-th day the store is
  open after today. Nothing is paid on the call; what a hold costs comes from the website.
- The hold being set up (conv.state.hold), what's missing, and the yes-or-no question.
"""

from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, hours, idnv, policy

IN_STOCK_FROM = 4  # 4 or more is "in stock"; the exact count isn't said
# What check_stock's `kind` can be. A service isn't stock, so the hold tools can't hold it.
KINDS = ("product", "service")
NO_HOLD_LINE = (
    "A service isn't an item in stock, so it can't be held or checked on this call. Say that "
    "briefly, answer anything else about it only from what you know about the store, and offer "
    "anything else."
)
MAX_UNCLEAR_PHONE = 3
READBACK_KEY = "hold"
NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


@func_description("[UTIL] Stock and hold helpers, not callable directly")
def holds(conv: Conversation):
    return "Hold helpers module."


def kind_of(value) -> str | None:
    """One of KINDS, or None for anything else."""
    text = str(value or "").strip().lower()
    return text if text in KINDS else None


def stock_line(conv, item: dict) -> str:
    """The item's stock at this store, as the caller may hear it."""
    count = item["stock"]
    if count >= IN_STOCK_FROM:
        return f"in stock ({IN_STOCK_FROM} or more; never say you don't know the exact count)"
    if count > 0:
        return f"only {count} left"
    if item["next_delivery"] is None:
        return "out of stock, with no delivery due"
    due = dates.today(conv) + timedelta(days=item["next_delivery"])
    return f"out of stock; the next delivery is due {dates.say_date(conv, due)}"


def checked(conv) -> list[str]:
    """Item ids check_stock has given the model on this call."""
    seen = conv.state.checked_items
    return list(seen) if isinstance(seen, list) else []


def mark_checked(conv, item_id: str) -> None:
    seen = checked(conv)
    if item_id not in seen:
        conv.state.checked_items = seen + [item_id]


def parse_quantity(value) -> int | None:
    """'4' or '4.0' -> 4; None if it isn't a whole number in digits."""
    text = str(value or "").strip()
    try:
        number = float(text)
    except ValueError:
        return None
    return int(number) if number == int(number) else None


def say_quantity(item: dict, quantity: int) -> str:
    words = NUMBER_WORDS[quantity] if quantity < len(NUMBER_WORDS) else str(quantity)
    if quantity == 1:
        article = "an" if item["one"][0] in "aeiou" else "a"
        return f"{article} {item['one']}"
    return f"{words} {item['many']}"


def quantity_problem(conv, item: dict, quantity: int | None) -> str:
    """Why this quantity can't be held, or empty."""
    if quantity is None or quantity < 1:
        return (
            "The quantity must be a whole number in digits ('1' for 'a' or 'an'). Ask how many "
            "they'd like held if they haven't said."
        )
    if item["stock"] == 0:
        return (
            f"The {item['one']} is {stock_line(conv, item)}. Tell the caller nothing can be held, "
            "and offer to take a special-order message (start_message, topic special_order)."
        )
    if quantity > item["stock"]:
        n = item["stock"]
        return (
            f"We have only {n} {item['one'] if n == 1 else item['many']}, not {quantity}. Nothing "
            f"is held yet. Tell the caller and ask if they'd like to hold {n}."
        )
    limit = policy.max_hold_quantity(conv)
    if quantity > limit:
        return (
            f"Holds are limited to {limit} of an item. Nothing is held yet. Ask if "
            f"they'd like to hold {limit}."
        )
    return ""


def new_hold(item_id: str, quantity: int | None) -> dict:
    return {
        "item_id": item_id,
        "quantity": quantity,
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "number": "",
    }


def hold_request(conv) -> dict | None:
    hold = conv.state.hold
    return dict(hold) if isinstance(hold, dict) else None


def contact(hold: dict) -> str:
    if not hold["phone"]:
        return ""
    if hold["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(hold["phone"])


def missing(hold: dict) -> str:
    if not hold["name"]:
        return "the name for the hold"
    if not hold["phone"]:
        return "the best phone number for the hold"
    return ""


def fields(conv, hold: dict) -> list[tuple[str, str]]:
    return [
        ("item", hold["item_id"]),
        ("quantity", str(hold["quantity"] or "")),
        ("name", hold["name"]),
        ("contact", contact(hold)),
    ]


def question(conv, hold: dict) -> str:
    """'Shall I hold four 16 by 25 by 1 furnace filters for you, on six one two, five five
    five, zero one four four'. A number the caller gave is read back; the calling number
    isn't."""
    item = api_client.get_item(conv, hold["item_id"])
    q = f"Shall I hold {say_quantity(item, hold['quantity'])} for you"
    if hold["phone"] and not hold["phone_from_caller_id"]:
        q += f", on {idnv.spell_phone(hold['phone'])}"
    return q


def hold_policy(conv) -> str:
    """The hold rules as the caller may hear them (holds topic)."""
    days = policy.hold_days(conv)
    last = (
        "the next day we're open"
        if days == 1
        else f"the {dates.ordinal(days)} day we're open after today"
    )
    return (
        f"We can hold up to {policy.max_hold_quantity(conv)} of an item, until closing on {last}. "
        "Nothing is paid over the phone."
    )


def until(conv) -> str:
    """'until 8pm on Thursday, October 15th', or 'until we close on Sunday, November 1st'."""
    day, close = hours.hold_until(conv, dates.today(conv), policy.hold_days(conv))
    if close:
        return f"until {close} on {dates.say_date(conv, day)}"
    return f"until we close on {dates.say_date(conv, day)}"


def hold_state(conv) -> str:
    hold = hold_request(conv) or {}
    if not hold:
        return confirm.call_state(
            ["Task: hold an item"], "Ask which item they'd like held."
        )
    item = api_client.get_item(conv, hold["item_id"]) or {"name": hold["item_id"]}
    gap = missing(hold)
    nxt = (
        f"Ask for {gap}, then call place_hold with the whole hold."
        if gap
        else "Wait for the caller's answer to the hold question, then call place_hold with "
        "caller_confirmed set from it."
    )
    lines = [
        "Task: hold an item for pickup",
        f"Item: {item['name']} (item_id {hold['item_id']})",
        f"Quantity: {hold['quantity'] or 'not given'}",
        "Name: " + (hold["name"] or "not given"),
        "Number: " + (contact(hold) or "not given"),
    ]
    return confirm.call_state(lines, nxt)
