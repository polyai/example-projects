"""Order rules, order selection, status wording, readbacks and the call-state block,
shared by every order task.

The flows stay one prompt and a tool each because the rules live here:
- which order the task is about: the model works out which order the caller means and
  passes its order number from the list a tool gave it; code only checks it's one of the
  caller's orders (pick_order);
- how orders are named: by their items, newest first, three at most, with the last four
  digits only when two orders hold the same items (listing / which_order_instruction);
- what each status means for the caller: one sentence per status group to say, and the
  details to give only if asked (status_parts); whether an order is late (late_days);
  which statuses need a colleague (needs_colleague);
- what can be cancelled or re-addressed, and the line that says why not
  (cancel_block / address_block);
- what the agent reads back (readback_text); whether the caller said yes is the model's
  call, never a turn count;
- the CALL STATE block every order return ends with. On voice a step prompt is rendered
  once, when the step is entered, so state shown in the prompt would freeze; the latest
  tool response is always current.
"""

import re
from datetime import date, timedelta
from typing import NamedTuple

import functions.api_client as api
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv, policy, store_info
from functions.clock import local_now
from functions.handoff import required_handoff as handoff

MAX_ORDERS_LISTED = 3
MAX_ORDER_MISSES = (
    2  # descriptions that match no order on the account; the last one transfers
)
ANYTHING_ELSE = "Is there anything else I can help with?"
NO_MATCH_LINE = (
    "I'm sorry, I can't find that order. I'll put you through to the team, who can look into "
    "it. One moment, please."
)
# Asked when the caller ID is on more than one account (idnv's caller-ID question).
CALLER_ID_QUESTION = "Is the number you're calling from the one on your account?"
NUMBER_ASK = "Sure, I can help with that. What's the phone number on your account?"

# Spoken output only: digits read one by one, and item counts.
_DIGIT_WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
]
_COUNT_WORDS = [
    "no",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
]


@func_description("[UTIL] Order rules and wording helpers, not callable directly")
def orders(conv: Conversation):
    return "Order helpers module."


def require(conv, resume: str):
    """idnv's gate, with the design's question for the phone number. A task switched off in
    real-time config (functions/connector_flows.py) transfers first."""
    off = connector_flows.switched_off(conv, resume)
    if off:
        return off
    gate = idnv.require(conv, resume, caller_id_question=CALLER_ID_QUESTION)
    if gate and gate.endswith("ask for the phone number on their account."):
        gate += f' Ask it in these words: "{NUMBER_ASK}"'
    return gate


# --- Speaking dates, digits and items -----------------------------------------


def today(conv) -> date:
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (TypeError, ValueError):
        return local_now(conv).date()


def _ordinal(n: int) -> str:
    suffix = (
        "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"{n}{suffix}"


def say_date(iso: str, conv) -> str:
    """'today', 'tomorrow', 'yesterday'; 'Thursday' within the week; 'Thursday the 5th'
    within two weeks; then 'Saturday, December 12th'. Past: 'Saturday' within the week,
    'last Monday, the 26th' within two weeks. Never the year."""
    day = date.fromisoformat(iso[:10])
    delta = (day - today(conv)).days
    weekday = day.strftime("%A")
    if delta == 0:
        return "today"
    if delta == 1:
        return "tomorrow"
    if delta == -1:
        return "yesterday"
    if 2 <= delta <= 6 or -6 <= delta <= -2:
        return weekday
    if 7 <= delta <= 13:
        return f"{weekday} the {_ordinal(day.day)}"
    if -13 <= delta <= -7:
        return f"last {weekday}, the {_ordinal(day.day)}"
    return f"{weekday}, {day.strftime('%B')} {_ordinal(day.day)}"


def on_date(iso: str, conv) -> str:
    """say_date with 'on' where English needs it: 'on Thursday', but 'tomorrow' and
    'last Monday, the 26th'."""
    said = say_date(iso, conv)
    if said in ("today", "tomorrow", "yesterday") or said.startswith("last "):
        return said
    return f"on {said}"


def say_digits(digits: str) -> str:
    return " ".join(_DIGIT_WORDS[int(d)] for d in digits if d.isdigit())


def last_four(order: dict) -> str:
    return re.sub(r"\D", "", order["order_number"])[-4:]


def _join(parts: list[str], word: str = "and") -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + f" {word} " + parts[-1]


def _list(parts: list[str], word: str = "and") -> str:
    """Orders in a list: 'the running shoes and socks, and the backpack'."""
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + f", {word} " + parts[-1]


def _item_name(item: dict, items: list[dict]) -> str:
    name = item["name"].lower()
    twins = [i for i in items if i["name"].lower() == name]
    if len(twins) > 1 and item["size"] and len({i["size"] for i in twins}) > 1:
        name += f" in a size {item['size']}"
    qty = int(item.get("quantity") or 1)
    if qty > 1:
        name = f"{_COUNT_WORDS[qty] if qty < 10 else qty} {name}"
    return name


def items_phrase(items: list[dict], brand: bool = True) -> str:
    """'Nike running shoes and socks' (brand on first mention), or 'running shoes and
    socks'. The size only when two items differ only by size."""
    names = [_item_name(i, items) for i in items]
    if not brand:
        return _join(names)
    brands = {i["brand"] for i in items}
    if len(brands) == 1 and items[0]["brand"]:
        return f"{items[0]['brand']} {_join(names)}"
    return _join(
        [f"{i['brand']} {n}".strip() for i, n in zip(items, names, strict=True)]
    )


def plural(items: list[dict]) -> bool:
    return (
        len(items) > 1
        or int(items[0].get("quantity") or 1) > 1
        or items[0]["name"].lower().endswith("s")
    )


class _Words:
    """Agreement for a group of items: 'is'/'are', 'it'/'them' and so on."""

    def __init__(self, items: list[dict]):
        p = plural(items)
        self.is_ = "are" if p else "is"
        self.was = "were" if p else "was"
        self.has = "have" if p else "has"
        self.hasnt = "haven't" if p else "hasn't"
        self.does = "do" if p else "does"
        self.it = "they" if p else "it"
        self.them = "them" if p else "it"
        self.its = "their" if p else "its"
        self.its_short = "they're" if p else "it's"
        self.s = "" if p else "s"


def same_items(a: dict, b: dict) -> bool:
    return items_phrase(a["items"], brand=False) == items_phrase(
        b["items"], brand=False
    )


def order_name(order: dict, orders_: list[dict] | None = None) -> str:
    """'the running shoes and socks'; with the last four digits, said digit by digit,
    only when another order holds the same items."""
    name = f"the {items_phrase(order['items'], brand=False)}"
    if orders_ and any(
        o["order_number"] != order["order_number"] and same_items(o, order)
        for o in orders_
    ):
        name += f" ending {say_digits(last_four(order))}"
    return name


def short_items(order: dict) -> str:
    return items_phrase(order["items"], brand=False)


# --- The caller's orders and which one they mean -------------------------------


def caller_orders(conv) -> list[dict]:
    customer = idnv.customer(conv)
    if not customer:
        return []
    return api.list_orders(conv, customer["id"])


def selected_order(conv, orders_: list[dict] | None = None) -> dict | None:
    wanted = conv.state.selected_order_number
    if not wanted:
        return None
    return next(
        (o for o in (orders_ or caller_orders(conv)) if o["order_number"] == wanted),
        None,
    )


def select(conv, order: dict | None) -> None:
    conv.state.selected_order_number = order["order_number"] if order else ""
    if order:
        conv.state.order_misses = 0


ALL_ORDERS = "all"  # order_number for every order on the account
NOT_LISTED = (
    "none"  # order_number when the order the caller describes isn't on the account
)
INVALID = "invalid"


class Pick(NamedTuple):
    order: dict | None  # the one order the task is about, or None
    chosen: list[
        dict
    ]  # the orders chosen: [order], or several for 'all' or no choice yet
    orders: list[dict]  # all the caller's orders
    problem: str = ""  # '', NOT_LISTED or INVALID


def pick_order(conv, order_number: str) -> Pick:
    """The order the model chose. order_number is one of the caller's order numbers, 'all',
    'none', or empty. Empty keeps the order already being discussed, and a caller with a
    single order needs no choice. Anything else is INVALID: code never guesses."""
    orders_ = caller_orders(conv)
    value = str(order_number or "").strip().casefold()
    if value in ("", ALL_ORDERS) and len(orders_) == 1:
        select(conv, orders_[0])
        return Pick(orders_[0], list(orders_), orders_)
    if not value:
        current = selected_order(conv, orders_)
        return Pick(current, [current] if current else list(orders_), orders_)
    if value == ALL_ORDERS:
        return Pick(None, list(orders_), orders_)
    if value == NOT_LISTED:
        return Pick(None, [], orders_, NOT_LISTED)
    match = next((o for o in orders_ if o["order_number"].casefold() == value), None)
    if match:
        select(conv, match)
        return Pick(match, [match], orders_)
    return Pick(None, [], orders_, INVALID)


def choices(orders_: list[dict]) -> str:
    """The caller's orders for the model, never to be read aloud: order number = items."""
    return "; ".join(f"{o['order_number']} = {order_name(o, orders_)}" for o in orders_)


def order_number_rule(orders_: list[dict]) -> str:
    """How the model passes order_number: an order number from this list, worked out from
    what the caller said (an item, or digits of the number)."""
    return (
        f"Pass order_number as one of these (never say the numbers): {choices(orders_)}. "
        "Work out from what the caller said (an item, or digits of the order number) which one "
        f"they mean. '{ALL_ORDERS}' for every order; '{NOT_LISTED}' if what they describe isn't "
        "any of these."
    )


def invalid_order(orders_: list[dict], order_number: str, task_tool: str) -> str:
    """The model passed something that isn't one of the caller's order numbers."""
    return (
        f"NOT AN ORDER ON THIS ACCOUNT: '{order_number}' isn't one of the caller's orders. "
        f"{order_number_rule(orders_)} Call {task_tool} again; if you can't tell which order "
        "they mean, ask them."
    )


def listing(orders_: list[dict]) -> str:
    """The three most recent orders by item: 'the hoodie and water bottle, the cap, and the
    jacket', then 'and a couple of older ones' if there are more."""
    names = [order_name(o, orders_) for o in orders_[:MAX_ORDERS_LISTED]]
    if len(orders_) > MAX_ORDERS_LISTED:
        names.append("a couple of older ones")
    return _list(names)


def count_word(n: int) -> str:
    return _COUNT_WORDS[n] if n < len(_COUNT_WORDS) else str(n)


def call_again(task_tool: str) -> str:
    """The last sentence of every return that needs another answer from the caller, so the
    model passes the answer to the tool (Dialog-RSN-1 won't repeat a call on its own)."""
    return f"Then call {task_tool} again with whatever they say, even if it's the same as before."


def which_order_line(orders_: list[dict], question: str) -> str:
    """What the caller hears when the agent needs to know which order."""
    many = count_word(len(orders_)) if len(orders_) <= MAX_ORDERS_LISTED else "a few"
    return f"I can see {many} recent orders: {listing(orders_)}. {question}"


def which_order_instruction(
    orders_: list[dict], conv, task_tool: str, question: str
) -> str:
    line = which_order_line(orders_, question)
    return (
        f'Ask: "{line}" Then call {task_tool} with the order they mean. '
        f"{order_number_rule(orders_)}"
    )


def no_matching_order(orders_: list[dict], conv, task_tool: str) -> str | dict:
    """The caller described an order that isn't on the account (order_number 'none'): a
    miss, counted here. The last miss transfers."""
    misses = int(conv.state.order_misses or 0) + 1
    conv.state.order_misses = misses
    if misses >= MAX_ORDER_MISSES:
        conv.state.order_misses = 0
        conv.write_metric("ORDER_NOT_MATCHED")
        return handoff(conv, "ORDER_NOT_FOUND", NO_MATCH_LINE, "CUSTOMER_SERVICE")
    line = (
        "I can't see that order on your account. The ones I can see are "
        f"{listing(orders_)}. Is it one of those?"
    )
    return (
        f'NO MATCHING ORDER (attempt {misses} of {MAX_ORDER_MISSES}): say "{line}" Then call '
        f"{task_tool} again with their answer. {order_number_rule(orders_)}"
    )


# --- Status ---------------------------------------------------------------------


def needs_colleague(order: dict) -> str:
    """A reason code when only a colleague can help with this order, else ''."""
    if order.get("hold"):
        return "ORDER_ON_HOLD"
    cancelled = [i for i in order["items"] if i["status"] == api.CANCELLED]
    if any(
        i["cancel_reason"] not in ("out_of_stock", "customer_request")
        for i in cancelled
    ):
        return "ORDER_CANCELLED_BY_STORE"
    return ""


def colleague_line(order: dict) -> str:
    return (
        f"I can see your {items_phrase(order['items'])} order, but it needs someone on the team "
        "to look at it. I'll put you through now. One moment, please."
    )


def _business_days_between(start: date, end: date) -> int:
    return sum(
        1
        for n in range(1, (end - start).days + 1)
        if (start + timedelta(n)).weekday() < 5
    )


def late_days(item: dict, conv) -> int | None:
    """Business days a shipped, undelivered item is past its expected date; None if it
    isn't late."""
    if item["status"] != api.SHIPPED or not item["expected_delivery"]:
        return None
    expected = date.fromisoformat(item["expected_delivery"][:10])
    now = today(conv)
    if expected >= now:
        return None
    return _business_days_between(expected, now)


def is_well_overdue(order: dict, conv) -> bool:
    """Late by more than the store's grace period (policy_late_order_grace_days)."""
    grace = policy.late_grace_days(conv)
    return any(
        (d := late_days(i, conv)) is not None and d > grace for i in order["items"]
    )


def is_late(order: dict, conv) -> bool:
    return any(late_days(i, conv) is not None for i in order["items"])


def _groups(order: dict, conv) -> list[tuple[str, list[dict]]]:
    """Items grouped by what the caller is told about them; cancelled items last."""
    groups: dict[tuple, list[dict]] = {}
    for item in order["items"]:
        key = (
            item["status"],
            item["carrier"],
            item["expected_delivery"],
            item["completed_on"],
            item["cancel_reason"],
        )
        groups.setdefault(key, []).append(item)
    out = [(key[0], items) for key, items in groups.items()]
    return sorted(out, key=lambda g: g[0] == api.CANCELLED)


def _city(item: dict) -> str:
    return (item["last_scan"] or "").split(",")[0].strip()


def _pickup_bring(conv) -> str:
    """What to bring to collect a pickup order (policy_id_required), or '' if nothing."""
    needed = policy.id_required(conv)
    return f"Just bring {needed}." if needed else ""


def pickup_policy(conv) -> str:
    """The pickup rules for the details: how long it's held, what to bring, and what happens
    if nobody collects it; '' if the store has none of them."""
    bits = []
    hold = policy.pickup_hold_days(conv)
    if hold:
        held = f"held for {hold} day{'' if hold == 1 else 's'}"
        if policy.uncollected_pickup_cancelled(conv):
            held += ", then cancelled if it isn't collected"
        bits.append(held)
    elif policy.uncollected_pickup_cancelled(conv):
        bits.append("cancelled if it isn't collected")
    needed = policy.id_required(conv)
    if needed:
        bits.append(f"bring {needed}")
    return ", ".join(bits)


def _group_sentence(
    status: str, items: list[dict], order: dict, conv, split: bool
) -> str:
    w = _Words(items)
    first = items[0]
    if status == api.CANCELLED:
        names = items_phrase(items, brand=False)
        whole = len(items) == len(order["items"])
        if first["cancel_reason"] == "customer_request":
            if whole:
                return "That order was cancelled at your request, so you won't be charged for it."
            return (
                f"The {names} {w.was} cancelled at your request, so you won't be charged for "
                f"{w.them}."
            )
        lead = f"The {names} from that order" if split else f"The {names}"
        return (
            f"{lead} {w.was} out of stock, I'm afraid, so we cancelled {w.them}, and you won't be "
            f"charged for {w.them}."
        )
    names = items_phrase(items)
    if status == api.SHIPPED:
        late = late_days(first, conv)
        if late is not None:
            due = on_date(first["expected_delivery"], conv)
            if late > policy.late_grace_days(conv):
                return (
                    f"Your {names} {w.was} due {due}, so {w.its_short} well overdue, I'm sorry. "
                    "The team can look into it with the carrier. Would you like me to put you "
                    "through?"
                )
            text = f"Your {names} {w.was} due {due}, so {w.its_short} running a little late, I'm sorry."
            if first["last_scan"]:
                when = (
                    f" {on_date(first['last_scan_on'], conv)}"
                    if first["last_scan_on"]
                    else ""
                )
                text += f" The last update was in {_city(first)}{when}."
            return text
        if first["expected_delivery"]:
            return (
                f"Your {names} {w.is_} on {w.its} way and should arrive "
                f"{on_date(first['expected_delivery'], conv)}."
            )
        carrier = f" with {first['carrier']}" if first["carrier"] else ""
        return (
            f"Your {names} {w.is_} on {w.its} way{carrier}, but I don't have a delivery date "
            f"for {w.them} yet."
        )
    if status == api.DELIVERED:
        when = (
            f" {on_date(first['completed_on'], conv)}" if first["completed_on"] else ""
        )
        return f"Your {names} {w.was} delivered{when}."
    if status == api.READY_FOR_PICKUP:
        return f"Your {names} {w.is_} ready to pick up in store. {_pickup_bring(conv)}".strip()
    if status == api.PICKED_UP:
        when = (
            f" {on_date(first['completed_on'], conv)}" if first["completed_on"] else ""
        )
        return f"Your {names} {w.was} picked up{when}."
    if order["fulfilment"] == "pickup":
        return (
            f"Your {names} {w.is_} still being prepared. We'll email you as soon as {w.its_short} "
            "ready to pick up in store."
        )
    return (
        f"Your {names} {w.is_} still being prepared, so {w.it} {w.hasnt} shipped yet. We'll "
        f"email you a tracking link as soon as {w.it} {w.does}."
    )


def say_status(order: dict, conv) -> str:
    """What to tell the caller about one order: one sentence per status group, the shipped
    part first."""
    groups = _groups(order, conv)
    split = len(groups) > 1
    return " ".join(
        _group_sentence(s, items, order, conv, split) for s, items in groups
    )


def status_details(order: dict, conv) -> str:
    """Details to give only if asked: carrier, last scan, ship date, delivery address, and
    the pickup policy."""
    parts = []
    for status, items in _groups(order, conv):
        first = items[0]
        names = items_phrase(items, brand=False)
        bits = []
        if first["carrier"]:
            bits.append(f"carrier {first['carrier']}")
        if first["last_scan"]:
            when = (
                f" {on_date(first['last_scan_on'], conv)}"
                if first["last_scan_on"]
                else ""
            )
            bits.append(f"last scanned in {first['last_scan']}{when}")
        if first["shipped_on"]:
            bits.append(f"shipped {on_date(first['shipped_on'], conv)}")
        if first["expected_delivery"] and status == api.SHIPPED:
            bits.append(f"expected {on_date(first['expected_delivery'], conv)}")
        if bits:
            parts.append(f"{names}: " + ", ".join(bits))
    if order["fulfilment"] == "pickup":
        rules = pickup_policy(conv)
        if rules:
            parts.append(f"pickup policy: {rules}")
        if not policy.pickup_hold_days(conv):
            parts.append(
                "how long it's held: if asked and you don't know, say "
                f'"{store_info.not_to_hand(conv, "that detail")}"'
                + (
                    ""
                    if store_info.attr(conv, "website_url")
                    else store_info.TEAM_FOLLOW
                )
            )
    elif order["shipping_address"]:
        parts.append(f"being delivered to {order['shipping_address']}")
    return "; ".join(parts)


def short_status(order: dict, conv) -> str:
    """One short clause for an order in a summary of several: 'your Adidas backpack hasn't
    shipped yet'."""
    if needs_colleague(order):
        return f"your {items_phrase(order['items'])} order needs someone on the team to look at it"
    groups = _groups(order, conv)
    status, items = groups[0]
    w = _Words(items)
    names = items_phrase(items)
    first = items[0]
    if status == api.CANCELLED:
        return f"your {items_phrase(order['items'])} order was cancelled"
    if status == api.SHIPPED:
        late = late_days(first, conv)
        if late is not None:
            due = on_date(first["expected_delivery"], conv)
            return f"your {names} {w.was} due {due}, so {w.its_short} running late"
        if first["expected_delivery"]:
            return (
                f"your {names} {w.is_} on {w.its} way and should arrive "
                f"{on_date(first['expected_delivery'], conv)}"
            )
        return f"your {names} {w.is_} on {w.its} way"
    if status == api.DELIVERED:
        when = (
            f" {on_date(first['completed_on'], conv)}" if first["completed_on"] else ""
        )
        return f"your {names} {w.was} delivered{when}"
    if status == api.READY_FOR_PICKUP:
        return f"your {names} {w.is_} ready to pick up in store"
    if status == api.PICKED_UP:
        return f"your {names} {w.was} picked up"
    if order["fulfilment"] == "pickup":
        return f"your {names} {w.is_} still being prepared"
    return f"your {names} {w.hasnt} shipped yet"


def summary_line(orders_: list[dict], conv) -> str:
    """Two orders: one sentence. Three: a sentence each."""
    shown = sorted(
        orders_[:MAX_ORDERS_LISTED], key=lambda o: not in_transit(o)
    )  # shipped first
    clauses = [short_status(o, conv) for o in shown]
    if len(clauses) == 2:
        text = f"{clauses[0]}, and {clauses[1]}."
        return text[0].upper() + text[1:]
    return " ".join(c[0].upper() + c[1:] + "." for c in clauses)


def not_received_line(order: dict, conv) -> str:
    """Delivered, but the caller hasn't got it: the one question before a transfer."""
    delivered = [i for i in order["items"] if i["status"] == api.DELIVERED]
    if not delivered:
        return ""
    w = _Words(delivered)
    when = (
        f" {on_date(delivered[0]['completed_on'], conv)}"
        if delivered[0]["completed_on"]
        else ""
    )
    return (
        f"I'm sorry about that. {w.it.capitalize()} show{w.s} as delivered{when}. Sometimes "
        "parcels are left with a neighbor or somewhere safe nearby. Have you had a chance to check?"
    )


def not_checked_line(conv) -> str:
    """For a caller who hasn't looked for a parcel marked delivered: look, and call back if it
    doesn't turn up within the store's wait (policy_missing_parcel_wait_days)."""
    wait = policy.missing_parcel_wait_days(conv)
    if wait:
        when = f"in {wait} day{'' if wait == 1 else 's'}"
        return (
            "It might be worth a quick look. If it still hasn't turned up "
            f"{when}, just give us a call back and we'll look into it."
        )
    return (
        "It might be worth a quick look. If it's still missing, just give us a call back and "
        "we'll look into it."
    )


def tracking_url(order: dict) -> str:
    return next(
        (
            i["tracking_url"]
            for i in order["items"]
            if i["status"] in (api.SHIPPED, api.DELIVERED) and i["tracking_url"]
        ),
        "",
    )


def in_transit(order: dict) -> bool:
    return any(i["status"] == api.SHIPPED for i in order["items"])


# --- What can change -------------------------------------------------------------


def items_with(order: dict, statuses: tuple) -> list[dict]:
    return [i for i in order["items"] if i["status"] in statuses]


def cutoff_passed(order: dict, conv) -> str:
    """The store's change window after ordering (policy_order_change_cutoff) as said aloud,
    if this unshipped order is past it; '' if it isn't, or the window is until it ships.
    Orders carry the day they were placed, so the age counts whole days."""
    minutes = policy.change_cutoff_minutes(conv)
    if minutes is None or not order.get("placed"):
        return ""
    try:
        age = (today(conv) - date.fromisoformat(order["placed"])).days * 1440
    except (TypeError, ValueError):
        return ""
    return policy.say_minutes(minutes) if age > minutes else ""


def return_line(items: list[dict], conv, returns_portal: bool) -> str:
    """How the caller can return items: in store, through the portal, and within the window,
    from the store's policies."""
    w = _Words(items)
    ways = []
    if policy.instore_returns(conv):
        ways.append("in any store")
    if returns_portal:
        ways.append("through our returns portal")
    window = policy.return_window_days(conv)
    within = f" within {window} day{'' if window == 1 else 's'}" if window else ""
    how = f" {' or '.join(ways)}" if ways else ""
    return f"can return {w.them}{how}{within}."


def cancel_block(order: dict, returns_portal: bool = False, conv=None) -> str:
    """Why this order can't be cancelled here, as the caller hears it, or '' if it can. The
    returns portal is named only when the store has one (returns_url). With no conv, the
    template's default policies apply."""
    if all(i["status"] == api.CANCELLED for i in order["items"]):
        return "That order's already been cancelled, so there's nothing more you need to do."
    moving = items_with(order, (api.SHIPPED,))
    done = items_with(order, (api.DELIVERED, api.PICKED_UP))
    if moving or done:
        items = moving or done
        w = _Words(items)
        lead = (
            f"Your {items_phrase(items)} {w.has} already shipped"
            if moving
            else f"Your {items_phrase(items)} {w.has} already been delivered"
        )
        after = (
            f"Once {w.it} arrive{'' if w.it == 'they' else 's'}, you"
            if moving
            else "You"
        )
        return (
            f"{lead}, so I'm afraid I can't cancel {w.them} now. {after} "
            f"{return_line(items, conv, returns_portal)}"
        )
    ready = items_with(order, (api.READY_FOR_PICKUP,))
    if ready:
        w = _Words(ready)
        waiting = "are" if w.it == "they" else "'s"
        sep = " " if waiting == "are" else ""
        lead = (
            f"Your {items_phrase(ready, brand=False)}{sep}{waiting} already waiting for you in "
            f"store, so I can't cancel {w.them} from here."
        )
        if policy.uncollected_pickup_cancelled(conv):
            return (
                f"{lead} If you don't want {w.them}, you can just not collect it, or I can put "
                "you through to the team to cancel it."
            )
        return f"{lead} If you don't want {w.them}, I can put you through to the team to cancel it."
    cutoff = cutoff_passed(order, conv)
    if cutoff:
        return (
            f"Orders can only be cancelled within {cutoff} of ordering, so I'm afraid I can't "
            "cancel this one now. The team may still be able to help."
        )
    return ""


def address_block(order: dict, conv=None) -> str:
    """Why this order's delivery address can't be changed, as the caller hears it, or ''.
    With no conv, the template's default policies apply."""
    if order["fulfilment"] == "pickup":
        return "That's a pickup order, so it'll be waiting for you in store rather than delivered."
    if all(i["status"] == api.CANCELLED for i in order["items"]):
        return "That order's been cancelled, so there's nothing on its way."
    moving = items_with(order, (api.SHIPPED,))
    if moving:
        w = _Words(moving)
        carrier = moving[0]["carrier"]
        page = (
            f"the {carrier} tracking page" if carrier else "the carrier's tracking page"
        )
        return (
            f"Your {items_phrase(moving, brand=False)} {w.has} already shipped, so I can't change "
            f"the address from here, I'm afraid. You might be able to redirect {w.them} on {page}."
        )
    done = items_with(order, (api.DELIVERED, api.PICKED_UP))
    if done:
        w = _Words(done)
        return (
            f"Your {items_phrase(done, brand=False)} {w.has} already been delivered, so I can't "
            "change the address now."
        )
    cutoff = cutoff_passed(order, conv)
    if cutoff:
        return (
            f"Delivery addresses can only be changed within {cutoff} of ordering, so I'm afraid "
            "I can't change this one now. The team may still be able to help."
        )
    return ""


# --- Readbacks ---------------------------------------------------------------------


def readback_text(
    conv, key: str, fields: list[tuple[str, str]]
) -> tuple[list[str], str]:
    """What to read back for `key`: every field the first time, then only the fields whose
    value changed since the last readback.

    Returns (labels, mode): mode is "full" the first time, "changes" when some fields
    changed, and "none" when the caller has already heard all of it.
    """
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    last = store.get(key)
    current = {label: value for label, value in fields if value}
    conv.state.readbacks = {**store, key: current}
    if last is None:
        return list(current), "full"
    changed = [label for label, value in current.items() if last.get(label) != value]
    changed += [label for label in last if label not in current]
    return changed, ("changes" if changed else "none")


def readback_is_current(conv, key: str, fields: list[tuple[str, str]]) -> bool:
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    current = {label: value for label, value in fields if value}
    return store.get(key) == current


def forget_readback(conv, key: str) -> None:
    store = dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}
    store.pop(key, None)
    conv.state.readbacks = store


def asked(conv, key: str, question: str = "") -> None:
    """Record the question a write's readback asked, so a no or a hedge can give it again."""
    if question:
        said = (
            dict(conv.state.readback_said)
            if isinstance(conv.state.readback_said, dict)
            else {}
        )
        said[key] = question
        conv.state.readback_said = said


def last_question(conv, key: str) -> str:
    said = (
        conv.state.readback_said if isinstance(conv.state.readback_said, dict) else {}
    )
    return said.get(key, "")


ON_YES = "On a yes"  # what counts as a yes is in rules.txt and the consent parameters


# --- Call state ---------------------------------------------------------------------


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    order = selected_order(conv)
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {idnv.state_line(conv)}",
        "- Order: " + (f"{order_name(order)} order" if order else "none chosen yet"),
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
