from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, orders
from functions.cross_sell_utils import leave_booking


@func_description(
    "The caller wants to order food for pickup. Call it as soon as that's clear, even if they're also naming items; then add the items."
)
def start_order(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "PLACE_ORDER", write_once=True)
    leave_booking(conv)
    o = orders.order(conv)
    if conv.current_flow == "take_order" and not o["placed"]:
        return (
            "You're already taking this order; carry on with add_item and review_order."
        )
    off = connector_flows.switched_off(conv, "take_order")
    if off:
        return off
    orders.save(conv, orders.new_order(orders.link_available(conv)))
    windows = orders.pickup_windows(conv, 1)
    if not windows:
        said = orders.say_open_now(conv)
        today = (
            f"{said} We take orders for pickup the same day while we're open."
            if said and "closed" in said
            else "No more orders can be ready today."
        )
        return (
            f"Tell the caller: {today} Don't take items. Offer to take a message for the manager "
            "or help with anything else."
        )
    conv.goto_flow("take_order")
    return (
        "Take the order. If the caller already named items, call add_item once for every item "
        "they named, all in this turn, before you reply; otherwise ask what they'd like. This call "
        "takes orders for pickup today, not delivery. "
        f"The earliest pickup for a small order is {orders.say_minutes(windows[0][0])}. Never list, "
        "suggest or price dishes yourself; the total is confirmed at pickup."
        f"\n\n{orders.order_state(conv)}"
    )
