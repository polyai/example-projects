from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, holds

FACTS = (
    "Nothing is paid over the phone; never say what a hold costs or how to pay for it."
)


@func_description(
    "The caller wants an item held for pickup. Call it once check_stock has given the item_id, with how many they want."
)
@func_parameter(
    "item_id", "The item_id check_stock gave, e.g. 'furnace_filter_16x25x1'."
)
@func_parameter(
    "quantity",
    "How many they want held, as a whole number in digits ('1' for 'a' or 'an'). Empty string if they haven't said.",
)
def start_hold(conv: Conversation, item_id: str, quantity: str):
    conv.write_metric("PRIMARY_INTENT", "HOLD", write_once=True)
    # The gate transfers first when real-time config switches holds off.
    gate = connector_flows.gate(conv, "place_hold")
    if gate:
        return gate
    key = str(item_id or "").strip().lower()
    item = api_client.get_item(conv, key) if key in holds.checked(conv) else None
    if not item:
        return "Call check_stock for the item first, then call start_hold with the item_id it gives."

    # No number said ("hold a leaf rake"): one. The hold question names the quantity, so the
    # caller hears it and can change it before anything is held.
    wanted = holds.parse_quantity(quantity) if str(quantity or "").strip() else 1
    problem = holds.quantity_problem(conv, item, wanted) if wanted is not None else ""
    if item["stock"] == 0:
        return holds.quantity_problem(conv, item, 1)
    conv.state.hold = holds.new_hold(key, None if problem else wanted)
    conv.goto_flow("place_hold")
    if problem:
        return (
            f"{problem} When they answer, call place_hold with the whole hold.\n\n"
            f"{holds.hold_state(conv)}"
        )
    if wanted is None:
        return (
            f"{FACTS} {holds.quantity_problem(conv, item, None)} Then call place_hold with the "
            f"whole hold.\n\n{holds.hold_state(conv)}"
        )
    # No CALL STATE here: its NEXT line would ask for the name before place_hold has seen what
    # the caller already said. place_hold tells the caller the stock and asks what's missing.
    return (
        f"Say nothing yet. Call place_hold now, in this same turn, with the whole hold: item_id "
        f"{key}, quantity {wanted}, and the name and number if the caller has already said them, "
        "including a name they gave when they introduced themselves ('This is Tom Brandt'); "
        f"empty strings if not. {FACTS}"
    )
