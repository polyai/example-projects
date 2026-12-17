from _gen import *  # <AUTO GENERATED>
from functions import orders


@func_description(
    "Remove one line from the order by its line number (see Items in the CALL STATE). For a change, remove the old line and add the new one with add_item."
)
@func_parameter("line", "The line number to remove, as digits, e.g. '1'.")
def remove_item(conv: Conversation, flow: Flow, line: str):
    o = orders.order(conv)
    if o["placed"]:
        return (
            f"Order {o['placed']} is already placed; it can't be changed on this call."
        )
    try:
        n = int(float(str(line).strip()))
    except (TypeError, ValueError):
        n = -1
    entry = next((x for x in o["lines"] if int(x["line"]) == n), None)
    if not entry:
        if not o["lines"]:
            return "The order is empty; there's nothing to remove."
        listing = "; ".join(f"line {x['line']}: {x['desc']}" for x in o["lines"])
        return f"No line {n}. Current lines: {listing}. Call remove_item with the right one."
    o["lines"] = [x for x in o["lines"] if x is not entry and int(x["line"]) != n]
    orders.save(conv, o)
    said = f"Removed line {n} ({entry['desc']})."
    if not o["lines"]:
        return f"{said} The order is now empty. Ask what they'd like instead.\n\n{orders.order_state(conv)}"
    return orders.after_change(conv, o, said) + f"\n\n{orders.order_state(conv)}"
