"""Point-of-sale and messaging client: stock, holds and messages for the store team.

Every tool reads and writes through this module, so connecting the point of sale (Shopify POS,
Square, Lightspeed) and the store team's inbox means replacing the bodies of the helpers below
and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock stock is MOCK_INVENTORY. What a call writes (holds, messages) is kept in conv.state, so
two test calls never see each other's changes. There are no fixture customers: the template
never looks up an existing hold, order or customer.
"""

import hashlib

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")

# TEMPLATE: sample stock for one store. `one` and `many` are how the item is said in a sentence;
# `next_delivery` is days from today until the next delivery, or None.
MOCK_INVENTORY = {
    "furnace_filter_16x25x1": {
        "name": "Furnace filter, 16 by 25 by 1, MERV 8",
        "one": "16 by 25 by 1 furnace filter",
        "many": "16 by 25 by 1 furnace filters",
        "price": 12,
        "stock": 30,
        "next_delivery": 2,
    },
    "furnace_filter_20x25x1": {
        "name": "Furnace filter, 20 by 25 by 1, MERV 8",
        "one": "20 by 25 by 1 furnace filter",
        "many": "20 by 25 by 1 furnace filters",
        "price": 13,
        "stock": 8,
        "next_delivery": 2,
    },
    "co_alarm": {
        "name": "Carbon monoxide alarm, plug-in",
        "one": "carbon monoxide alarm",
        "many": "carbon monoxide alarms",
        "price": 39,
        "stock": 5,
        "next_delivery": 5,
    },
    "smoke_alarm": {
        "name": "Smoke alarm, 10-year battery",
        "one": "smoke alarm",
        "many": "smoke alarms",
        "price": 34,
        "stock": 9,
        "next_delivery": None,
    },
    "space_heater": {
        "name": "Ceramic space heater, 1500 watt",
        "one": "ceramic space heater",
        "many": "ceramic space heaters",
        "price": 59,
        "stock": 2,
        "next_delivery": 5,
    },
    "snow_shovel": {
        "name": "Snow shovel, 24 inch",
        "one": "24-inch snow shovel",
        "many": "24-inch snow shovels",
        "price": 29,
        "stock": 0,
        "next_delivery": 9,
    },
    "ice_melt_50lb": {
        "name": "Ice melt, 50-pound bag",
        "one": "50-pound bag of ice melt",
        "many": "50-pound bags of ice melt",
        "price": 24,
        "stock": 40,
        "next_delivery": 2,
    },
    "leaf_rake": {
        "name": "Leaf rake, 30 inch",
        "one": "30-inch leaf rake",
        "many": "30-inch leaf rakes",
        "price": 22,
        "stock": 11,
        "next_delivery": None,
    },
    "pipe_clamp_34": {
        "name": "Pipe repair clamp, 3/4 inch",
        "one": "3/4-inch pipe repair clamp",
        "many": "3/4-inch pipe repair clamps",
        "price": 16,
        "stock": 4,
        "next_delivery": 2,
    },
}

# What callers say for each item, normalised (lower case, single spaces). The first group that
# matches wins, so sizes come before the general name.
MOCK_SYNONYMS = [
    (
        ["16x25x1", "16x25", "16 by 25", "sixteen by twenty five"],
        ["furnace_filter_16x25x1"],
    ),
    (
        ["20x25x1", "20x25", "20 by 25", "twenty by twenty five"],
        ["furnace_filter_20x25x1"],
    ),
    (
        ["furnace filter", "air filter", "hvac filter", "furnace filters", "filter"],
        ["furnace_filter_16x25x1", "furnace_filter_20x25x1"],
    ),
    (
        ["carbon monoxide", "co alarm", "co detector", "co2 detector", "monoxide"],
        ["co_alarm"],
    ),
    (["smoke alarm", "smoke detector", "fire alarm"], ["smoke_alarm"]),
    (["space heater", "heater", "ceramic heater", "portable heater"], ["space_heater"]),
    (["snow shovel", "shovel"], ["snow_shovel"]),
    (["ice melt", "rock salt", "salt", "de icer", "deicer"], ["ice_melt_50lb"]),
    (["leaf rake", "rake"], ["leaf_rake"]),
    (["pipe clamp", "pipe repair clamp", "repair clamp", "clamp"], ["pipe_clamp_34"]),
]


@func_description("[UTIL] Point-of-sale and messaging client, not callable directly")
def api_client(conv: Conversation):
    return "Point-of-sale client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your point of sale or messaging here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"holds": [], "messages": []}
    return changes


def _normalise(text) -> str:
    return " ".join(str(text or "").lower().replace("-", " ").replace('"', " ").split())


def find_items(conv, text) -> list[str]:
    """Item ids that match what the caller said: one, several (sizes to choose from) or none.

    Lenient until go-live: on mock data, an item that isn't in the sample stock is found as a
    demo item named as the caller said it, in stock with no price (demo_item), so a store's
    first test call works with whatever it sells. MOCK_NOT_STOCKED stays strict, to test the
    not-found path; the real lookup is always strict.
    """
    if not use_mock_api(conv):
        _real_api_missing("find_items")
    t = _normalise(text)
    key = t.replace(" ", "_")
    if key in MOCK_INVENTORY or key in _demo_items(conv):
        return [key]
    compact = t.replace(" ", "")
    for phrases, ids in MOCK_SYNONYMS:
        if any(p in t or p.replace(" ", "") in compact for p in phrases):
            return list(ids)
    if any(p in t for p in MOCK_NOT_STOCKED):
        return []
    demo = demo_item(conv, text)
    return [demo] if demo else []


def get_item(conv, item_id: str) -> dict | None:
    """The item and this store's stock, less anything already held on this call."""
    if not use_mock_api(conv):
        _real_api_missing("get_item")
    item_id = str(item_id or "").strip().lower()
    item = MOCK_INVENTORY.get(item_id) or _demo_items(conv).get(item_id)
    if not item:
        return None
    held = sum(
        h["quantity"] for h in _changes(conv)["holds"] if h["item_id"] == item_id
    )
    return {**item, "id": item_id, "stock": max(0, item["stock"] - held)}


# --- Lenient until go-live --------------------------------------------------------

# On mock data these stay "not in the stock system", to test the special-order path.
MOCK_NOT_STOCKED = ("hot tub", "lawn tractor")
DEMO_STOCK = 12
DEMO_PREFIX = "demo_"
# Words that name no item on their own.
_NOT_AN_ITEM = {
    "",
    "it",
    "that",
    "this",
    "something",
    "anything",
    "item",
    "items",
    "stuff",
    "one",
}


def _demo_items(conv) -> dict:
    items = conv.state.demo_items
    return dict(items) if isinstance(items, dict) else {}


def demo_item(conv, text) -> str:
    """A demo item for what the caller asked for, on mock data only: in stock, no price, no
    delivery date. Returns its item id, or "" when the text names no item or the mock is off."""
    if not use_mock_api(conv):
        return ""
    said = " ".join(str(text or "").replace('"', " ").split()).strip(" .?!")
    words = said.lower().split()
    while words and words[0] in ("a", "an", "the", "some", "any"):
        words = words[1:]
    name = " ".join(words)
    if name in _NOT_AN_ITEM or len(name) > 60:
        return ""
    key = DEMO_PREFIX + "_".join(name.replace("-", " ").split())
    many = name if name.endswith("s") else f"{name}s"
    items = _demo_items(conv)
    items[key] = {
        "name": name,
        "one": name,
        "many": many,
        "price": None,
        "stock": DEMO_STOCK,
        "next_delivery": None,
        "demo": True,
    }
    conv.state.demo_items = items
    return key


def create_hold(conv, hold: dict) -> str:
    """Hold stock for pickup. Returns the hold number the caller is given."""
    if not use_mock_api(conv):
        _real_api_missing("create_hold")
    changes = _changes(conv)
    seed = f"{hold['item_id']}{hold['quantity']}{hold['name']}{hold['phone']}{len(changes['holds'])}"
    number = str(1000 + int(hashlib.md5(seed.encode()).hexdigest(), 16) % 9000)
    changes["holds"] = changes["holds"] + [{"number": number, **hold}]
    conv.state.mock_changes = changes
    conv.log.info("Mock hold", number=number, item_id=hold["item_id"])
    return number


def save_message(conv, message: dict) -> str:
    """Leave a message for the store team. Returns its id."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info(
        "Mock message", topic=message.get("topic"), urgent=message.get("urgent")
    )
    return record["id"]
