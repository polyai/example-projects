from _gen import *  # <AUTO GENERATED>
from functions import idnv, repair_orders


@func_description(
    "The verified caller asks about a different repair order, or the status again. Call it with the order number they give."
)
@func_parameter(
    "order_number", "The repair order number, digits only. Empty if not given."
)
def check_repair_status(conv: Conversation, flow: Flow, order_number: str):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "repair_status")
    listed = repair_orders.orders(conv)
    if not listed:
        return repair_orders.no_orders_text()
    wanted = repair_orders.order_digits(order_number)
    match = next((o for o in listed if wanted and o["number"] == wanted), None)
    if match or not wanted:
        order = match or listed[0]
        conv.state.status_order = order["number"]
        return repair_orders.status_text(conv, order)
    unclear = int(conv.state.order_unclear or 0) + 1
    conv.state.order_unclear = unclear
    if unclear >= repair_orders.MAX_UNCLEAR:
        return (
            "That order number isn't on this account either. Say so, tell them about the order "
            "that is (below), and offer to take a message for the service team (call "
            "start_message if they want one). "
            + repair_orders.status_text(conv, listed[0])
        )
    return (
        f"NOT ON THIS ACCOUNT (attempt {unclear} of {repair_orders.MAX_UNCLEAR}): order "
        f"{repair_orders.spell_order(wanted)} isn't on this account. Say so without saying "
        "anything about it, and ask them to check the number. Then call check_repair_status "
        "again with whatever they say, even if it's the same."
    )
