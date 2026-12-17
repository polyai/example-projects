from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, holds

NOT_FOUND = (
    "NOT FOUND. That item isn't in the stock system. Tell the caller you can't see it, and "
    "offer to take a special-order message for the store team (call start_message with "
    "topic special_order). If they describe it another way, call check_stock again with "
    "that."
)


@func_description(
    "Check whether we have an item in stock in the store. Call it before saying whether something is in stock, giving a price, or holding it. Call it again whenever the caller names a size or another item."
)
@func_parameter(
    "item",
    "The item in the caller's own words, with any size, e.g. '16x25 furnace filter' or 'CO detector'.",
)
@func_parameter(
    "kind",
    "What the caller is asking about. 'product': any item, sold off the shelf or made to order. 'service': a service rather than an item, such as a repair, a refill or a fitting.",
)
def check_stock(conv: Conversation, item: str, kind: str):
    gate = connector_flows.gate(conv, "check_stock")
    if gate:
        return gate
    wanted = holds.kind_of(kind)
    if wanted is None:
        return (
            f"kind must be one of: {', '.join(holds.KINDS)}. Call check_stock again with the "
            "one that fits what the caller asked about."
        )
    if wanted != "product":
        return f"{holds.NO_HOLD_LINE} Answer anything else about it from what you know."
    try:
        ids = api_client.find_items(conv, item)
    except Exception:
        conv.log.error("find_items failed", exc_info=True)
        return (
            "STOCK SYSTEM DOWN. Say you can't check stock at the moment and offer to take a "
            "message for the store team (call start_message)."
        )
    if not ids:
        return NOT_FOUND
    if len(ids) > 1:
        sizes = "; ".join(
            it["name"] for i in ids if (it := api_client.get_item(conv, i))
        )
        return f"SIZES. Several match ({sizes}). Ask which they need, then call check_stock again."

    found = api_client.get_item(conv, ids[0])
    if not found:
        return NOT_FOUND
    holds.mark_checked(conv, found["id"])
    conv.write_metric("STOCK_CHECKED", found["id"])
    price = (
        f"Price {found['price']} dollars: never say it unless the caller asked the price."
        if found.get("price") is not None
        else "No price in the stock system: if asked, say you don't have the price to hand."
    )
    head = (
        f"{'IN STOCK' if found['stock'] else 'OUT OF STOCK'}. item_id {found['id']}: "
        f"{found['name']}, {holds.stock_line(conv, found)}. {price}"
    )
    if not found["stock"]:
        return (
            f"{head} Tell the caller in a sentence. Nothing can be held; offer a special-order "
            "message (start_message) if they'd like one."
        )
    return (
        f"{head} If the caller has already asked for it to be held ('can you hold', 'put one "
        f"aside'), don't ask whether they want a hold: call start_hold in this same turn with "
        f"item_id {found['id']} and the quantity they said (empty if they said no number). "
        "Otherwise tell the caller in a sentence, and you may offer to hold it."
    )
