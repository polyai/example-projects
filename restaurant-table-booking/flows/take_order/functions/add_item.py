from _gen import *  # <AUTO GENERATED>
from functions import menu, orders
from functions.config_utils import get_catering_items


@func_description(
    "Add one item line to the order, as the caller named it; it says what to ask if anything is missing. Call it for every item before acknowledging it, once per item (several calls in one turn if they give several items)."
)
@func_parameter(
    "item",
    "The dish as the caller said it, with any size, option or change they gave, e.g. 'large pepperoni pizza with extra mushrooms' or 'chicken pad thai, no peanuts'. Without the count, which goes in quantity.",
)
@func_parameter(
    "quantity",
    "How many of this item, as a whole number in digits, e.g. '2'. Empty for one.",
)
def add_item(conv: Conversation, flow: Flow, item: str, quantity: str):
    o = orders.order(conv)
    if o["placed"]:
        return (
            f"Order {o['placed']} is already placed. For anything more, call start_order to "
            "start a new order."
        )
    line, ask = menu.build_line(item, quantity, get_catering_items(conv))
    if not line:
        return f"Not added. {ask}\n\n{orders.order_state(conv)}"
    line["line"] = o["next_line"]
    o["lines"] = o["lines"] + [line]
    o["next_line"] += 1
    orders.save(conv, o)
    said = f"Added line {line['line']}: {line['desc']}."
    return orders.after_change(conv, o, said) + f"\n\n{orders.order_state(conv)}"
