from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, holds, idnv
from functions.handoff import required_handoff

ON_YES = "When the caller agrees, call place_hold again with the whole hold and caller_confirmed='true'."
CALL_AGAIN = "Then call place_hold again with whatever they say, even if it's the same."
DIGIT_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def _set_name(hold: dict, name) -> None:
    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        hold["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )


def _done(conv, hold: dict, item: dict, number: str) -> str:
    verb = "is" if hold["quantity"] == 1 else "are"
    spoken = " ".join(DIGIT_WORDS[int(d)] for d in number)
    what = holds.say_quantity(item, hold["quantity"])
    done = (
        f"Done: {what} {verb} held for you {holds.until(conv)}, hold number {spoken}."
    )
    return (
        f"HELD: hold number {number}. Say: \"{done}\" Then ask if there's anything else. Don't "
        "place it again."
    )


@func_description(
    "Place a pickup hold. Call it whenever the caller gives or changes the item, quantity, name or number; it gives you the yes-or-no question, and places the hold when called again after a clear yes. Pass the whole hold on every call."
)
@func_parameter("item_id", "The item_id of the item being held, from check_stock.")
@func_parameter(
    "quantity", "How many to hold, as a whole number in digits ('1' for 'a' or 'an')."
)
@func_parameter(
    "name", "The name for the hold, as the caller said it. Empty if not given yet."
)
@func_parameter(
    "phone_number",
    "The number the caller gave for the hold, as digits, e.g. '6125550144'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'go ahead'), is agreement. 'Hmm', a question back, a change or silence: 'false'.",
)
def place_hold(
    conv: Conversation,
    flow: Flow,
    item_id: str,
    quantity: str,
    name: str,
    phone_number: str,
    caller_confirmed: str,
):
    hold = holds.hold_request(conv)
    key = str(item_id or "").strip().lower()
    if key and (not hold or key != hold["item_id"]):
        if not api_client.get_item(conv, key):
            return "Call check_stock for the item first, then call place_hold with the item_id it gives."
        holds.mark_checked(conv, key)
        previous = hold or holds.new_hold(key, None)
        hold = {**previous, "item_id": key}
    if not hold:
        return "Call check_stock for the item first, then start_hold with the item_id it gives."
    item = api_client.get_item(conv, hold["item_id"])
    if not item:
        return "Call check_stock for the item first, then start_hold with the item_id it gives."

    if str(quantity or "").strip():
        wanted = holds.parse_quantity(quantity)
        problem = holds.quantity_problem(conv, item, wanted)
        if problem:
            hold["quantity"] = None
            conv.state.hold = hold
            return f"{problem} {CALL_AGAIN}\n\n{holds.hold_state(conv)}"
        hold["quantity"] = wanted
    _set_name(hold, name)
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if not digits and not idnv.digits_of(phone_number):
            return (
                "phone_number must be the digits the caller said, e.g. '6125550144' (empty for "
                "the number they're calling from). Call place_hold again with the digits."
            )
        if digits:
            hold["phone"], hold["phone_from_caller_id"] = digits, False
        elif idnv.digits_of(phone_number):
            hold["phone_unclear"] += 1
            conv.state.hold = hold
            if hold["phone_unclear"] >= holds.MAX_UNCLEAR_PHONE:
                return required_handoff(
                    conv,
                    "HOLD_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to the "
                    "store team. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {hold['phone_unclear']} of {holds.MAX_UNCLEAR_PHONE}): "
                f"ask for the whole number, starting with the area code. {CALL_AGAIN}\n\n"
                f"{holds.hold_state(conv)}"
            )
    calling = idnv.normalize_phone(conv.state.caller_phone)
    if not hold["phone"] and hold["name"] and idnv.is_valid_phone(calling):
        hold["phone"], hold["phone_from_caller_id"] = calling, True
    conv.state.hold = hold

    if not hold["quantity"]:
        return (
            f"Ask how many they'd like held. {CALL_AGAIN}\n\n{holds.hold_state(conv)}"
        )
    # The caller hears the stock once, in the first reply of the hold: a later tool response
    # replaces start_hold's, so the line travels with whatever is asked next.
    stock = ""
    if not hold.get("stock_said"):
        hold["stock_said"] = True
        conv.state.hold = hold
        stock = f"Start by telling the caller the {item['one']} is {holds.stock_line(conv, item)}. "
    gap = holds.missing(hold)
    if gap:
        return (
            f"Saved so far. {stock}If the caller already said {gap} at any point in the call "
            "(a name when they introduced themselves, 'This is Tom Brandt'), call place_hold "
            f"again now with it instead of asking. Otherwise ask for {gap}, then call place_hold "
            "with the whole hold."
            f"\n\n{holds.hold_state(conv)}"
        )

    question = holds.question(conv, hold)
    fields = holds.fields(conv, hold)
    if not confirm.readback_is_current(conv, holds.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, holds.READBACK_KEY, fields)
        extra = (
            f"name: {changed['name']}"
            if mode == "changes" and "name" in changed
            else ""
        )
        ask = confirm.ask_yes_no(question, extra, stock.strip())
        return f"NOT HELD YET. {ask} {ON_YES}\n\n{holds.hold_state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, ON_YES)

    problem = holds.quantity_problem(conv, item, hold["quantity"])
    if problem:
        hold["quantity"] = None
        conv.state.hold = hold
        confirm.forget_readback(conv, holds.READBACK_KEY)
        return f"{problem} {CALL_AGAIN}"
    try:
        number = api_client.create_hold(
            conv,
            {
                "item_id": hold["item_id"],
                "quantity": hold["quantity"],
                "name": hold["name"],
                "phone": hold["phone"],
            },
        )
    except Exception:
        conv.log.error("create_hold failed", exc_info=True)
        return required_handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't place that hold just now. Let me put you through to the store "
            "team. One moment please.",
        )
    conv.write_metric("HOLD_PLACED", hold["item_id"])
    confirm.forget_readback(conv, holds.READBACK_KEY)
    conv.state.hold = None
    conv.exit_flow()
    return _done(conv, hold, item, number)
