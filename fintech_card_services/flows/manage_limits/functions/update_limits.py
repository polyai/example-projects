import re

from _gen import *  # <AUTO GENERATED>
from functions import api_client, cards, policy
from functions.handoff import transfer

READBACK_KEY = "limits"
LABELS = {"daily": "daily limit", "per_purchase": "per-purchase limit"}


def _ranges(conv) -> dict:
    """Each limit's (lowest, highest), from the business's policy attributes."""
    return {
        "daily": policy.daily_spend_range(conv),
        "per_purchase": policy.purchase_spend_range(conv),
    }


def _amount(value) -> tuple[float | None, bool]:
    """(amount, ok). '1500', '$1,500', '1500.00' -> (1500.0, True); empty -> (None, True),
    unchanged. Only formatting ($, commas, spaces) is stripped; anything that isn't then a
    positive number in digits is not ok, so the model asks again."""
    text = re.sub(r"[$,\s]", "", str(value or ""))
    if not text:
        return None, True
    if not text.isascii() or not text.replace(".", "", 1).isdigit():
        return None, False
    amount = float(text)
    return (amount, True) if amount > 0 else (None, False)


def _request(conv) -> dict:
    req = conv.state.limits_request
    return dict(req) if isinstance(req, dict) else {"daily": None, "per_purchase": None}


def _current(card) -> dict:
    return {"daily": card["daily_limit"], "per_purchase": card["per_purchase_limit"]}


def _new_values(card, req) -> dict:
    current = _current(card)
    return {k: req[k] if req[k] is not None else current[k] for k in current}


def _changes(card, req) -> dict:
    current = _current(card)
    return {
        k: req[k] for k in ("daily", "per_purchase") if req[k] not in (None, current[k])
    }


def _fields(card, req) -> list[tuple[str, str]]:
    return [(k, cards.money_words(v)) for k, v in _changes(card, req).items()]


def _on_card(conv, card) -> str:
    active = [c for c in cards.member_cards(conv) if c["status"] == "active"]
    return f" on your {card['type']} card" if len(active) > 1 else ""


def _build(conv, card, req):
    current = _current(card)
    new = _changes(card, req)

    def build(changed) -> str:
        question = (
            "Shall I make that change?"
            if len(new) == 1
            else "Shall I make those changes?"
        )
        if changed and len(changed) == 1 and len(new) == 1:
            amount = cards.money_words(new[changed[0]], unit=False)
            return f"{amount[0].upper()}{amount[1:]}, then. {question}"
        parts = [
            f"your {LABELS[k]} going {'up' if v > current[k] else 'down'} from "
            f"{cards.money_words(current[k], unit=False)} to {cards.money_words(v)}"
            for k, v in new.items()
        ]
        return f"So that's {', and '.join(parts)}{_on_card(conv, card)}. {question}"

    return build


def limits_intro(conv) -> str:
    card = cards.selected_card(conv)
    if not card:
        return "No card is picked yet. Ask which card they mean, then call choose_card with it."
    current = _current(card)
    daily = cards.money_words(current["daily"])
    per = cards.money_words(current["per_purchase"])
    described = cards.describe_card(card)
    return (
        f"Their {described}: daily limit {daily}, per-purchase limit {per}. A new amount already "
        'given → call update_limits with it now. A change with no amount yet → say: "The daily '
        f'limit on your {described} is {daily}. What would you like it to be?" (or the '
        "per-purchase one)."
    )


def _range_line(conv, key: str, amount: float) -> str:
    lo, hi = _ranges(conv)[key]
    if amount > hi:
        return (
            f"I'm afraid the highest {LABELS[key]} I can set is {cards.money_words(hi)}. Would "
            "you like it set to that, or something lower?"
        )
    return (
        f"I'm afraid the lowest {LABELS[key]} I can set is {cards.money_words(lo)}. Would you like "
        "it set to that, or something higher?"
    )


@func_description(
    "Change the card's spending limits. Call it whenever the caller gives or changes a new limit: it checks the rules, changes nothing and returns the readback. Once the caller agrees to the readback question, call it with caller_confirmed='true'."
)
@func_parameter(
    "daily_limit",
    "The new daily limit in dollars, digits only, e.g. 1500. Empty string if not given or unchanged.",
)
@func_parameter(
    "per_purchase_limit",
    "The new per-purchase (per-transaction) limit in dollars, digits only, e.g. 500. Empty string if not given or unchanged.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure' or 'sounds good' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, changing that now.", 3), ("Just a moment.", 3)],
)
def update_limits(
    conv: Conversation,
    flow: Flow,
    daily_limit: str,
    per_purchase_limit: str,
    caller_confirmed: str,
):
    if not cards.verified(conv):
        return cards.gate(conv, "manage_limits")
    conv.state.task = "limits"
    card = cards.selected_card(conv)
    if not card:
        return cards.select_card_for_task(conv, "limits") or limits_intro(conv)
    if card["status"] != "active":
        line = cards.NOT_ELIGIBLE["limits"].get(card["status"], "")
        return cards.tell(line)

    req = _request(conv)
    for key, name, value in (
        ("daily", "daily_limit", daily_limit),
        ("per_purchase", "per_purchase_limit", per_purchase_limit),
    ):
        amount, ok = _amount(value)
        if not ok:
            return (
                f"NOT CHANGED: pass {name} as a dollar amount in digits, like 1500, or empty if "
                f"unchanged; '{value}' isn't one. Ask for the amount if you didn't catch it."
            )
        if amount is not None:
            req[key] = amount

    # Rules: each limit within its range, and the per-purchase limit no higher than the daily one.
    ranges = _ranges(conv)
    for key in ("daily", "per_purchase"):
        lo, hi = ranges[key]
        if req[key] is not None and not lo <= req[key] <= hi:
            bad = req[key]
            req[key] = None
            conv.state.limits_request = req
            conv.write_metric("SPENDING_LIMIT_OUT_OF_RANGE")
            return f'NOT CHANGED. Say: "{_range_line(conv, key, bad)}" Then call again with their answer.'
    new = _new_values(card, req)
    if new["per_purchase"] > new["daily"]:
        conv.state.limits_request = req
        return (
            "NOT CHANGED. Say: \"The per-purchase limit can't be higher than the daily one, which "
            f'is {cards.money_words(new["daily"])}. Would you like to raise the daily limit too?" '
            "Then call again with their answer."
        )
    conv.state.limits_request = req

    fields = _fields(card, req)
    if not fields:
        return (
            "NOT CHANGED: no new amount yet. Ask what they'd like the new limit to be, then call "
            "again with it."
        )
    if not cards.readback_is_current(conv, READBACK_KEY, fields):
        return cards.ask(
            conv, READBACK_KEY, fields, _build(conv, card, req), "NOT CHANGED YET"
        )
    problem = cards.confirm_problem(conv, READBACK_KEY, caller_confirmed)
    if problem:
        return problem

    try:
        result = api_client.update_limits(
            conv, card["id"], new["daily"], new["per_purchase"]
        )
    except Exception:
        conv.log.error("update_limits failed", exc_info=True)
        return transfer(conv, "API_ERROR")

    changed = _changes(card, req)
    conv.write_metric("SPENDING_LIMIT_UPDATED")
    conv.state.limits_request = None
    conv.state.task = ""
    cards.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    now = " and ".join(
        f"your {LABELS[k]} is now "
        f"{cards.money_words(result['daily_limit' if k == 'daily' else 'per_purchase_limit'])}"
        for k in changed
    )
    return (
        f"CHANGED. Say: \"{now[0].upper()}{now[1:]}, and that's in place straight away. Is there "
        'anything else I can help with?"'
    )
