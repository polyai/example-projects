from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions import api_client, cards, policy
from functions.handoff import transfer

READBACK_KEY = "dispute"
# Each reason as it ends the readback, and as it's read back alone after a correction.
REASONS = {
    "unauthorized": (", which you didn't make", "as one you didn't make"),
    "duplicate": (", as a duplicate charge", "as a duplicate charge"),
    "goods_not_received": (
        ", for something you didn't receive",
        "for something you didn't receive",
    ),
    "incorrect_amount": (", as the wrong amount", "as the wrong amount"),
    "defective_goods": (
        ", for something that arrived faulty",
        "for something that arrived faulty",
    ),
}


def pending_line(conv) -> str:
    days = policy.pending_clear_days(conv)
    within = "a day" if days == 1 else f"{cards.number_words(days)} days"
    return (
        "That one's still pending, so I can't dispute it until it's gone through, usually within "
        f"{within}. If it doesn't look right, I'd suggest blocking the card in the meantime. Shall "
        "I do that?"
    )


def too_old_line(conv, days: int) -> str:
    return (
        "I'm afraid that charge is more than "
        f"{cards.number_words(days)} days old, which is past the time for raising a dispute here. "
        "Our disputes team can talk you through the options. Shall I put you through?"
    )


def _age_days(conv, charge: dict) -> int:
    try:
        return (api_client._today(conv) - date.fromisoformat(charge["date"])).days
    except (KeyError, TypeError, ValueError):
        return 0


OLDER_LINE = (
    "I can only see the last couple of weeks here. Our disputes team can look further back. "
    "Shall I put you through?"
)


def _charges(conv) -> list[dict]:
    by_id = {c["id"]: c for c in cards.member_cards(conv)}
    txns = api_client.recent_transactions(conv, list(by_id))
    return [{**t, "card": by_id[t["card_id"]]} for t in txns]


def _merchant(name: str) -> str:
    """'Unknown Merchant - Lagos' -> 'Unknown Merchant in Lagos'."""
    return name.replace(" - ", " in ")


MAX_LISTED = 10  # the recent window, newest first


def recent_charges_text(conv) -> str:
    """The recent charges for the model, newest first, in the pairs it reads out when the
    caller isn't sure: ID (never said), the charge as said in a quick list, the card when the
    member has several, and pending. Capped."""
    today = api_client._today(conv)
    several = cards.several_cards(conv)
    listed = [
        f"[{t['id']}] {cards.money_casual(t['amount'])} at {_merchant(t['merchant'])} "
        f"{cards.say_day(t['date'], today)}"
        + (f", {t['card']['type']} card" if several else "")
        + (" (pending)" if t["status"] == "pending" else "")
        for t in _charges(conv)[:MAX_LISTED]
    ]
    return "; ".join(" and ".join(listed[i : i + 2]) for i in range(0, len(listed), 2))


def _request(conv) -> dict:
    req = conv.state.dispute_request
    return dict(req) if isinstance(req, dict) else {"transaction_id": "", "reason": ""}


def _charge_text(conv, charge: dict) -> str:
    """The amount and merchant; the card only when the member has several; the day only when
    two listed charges share the merchant."""
    text = f"{cards.money_words(charge['amount'])} at {_merchant(charge['merchant'])}"
    same_shop = [t for t in _charges(conv) if t["merchant"] == charge["merchant"]]
    if len(same_shop) > 1:
        text += f" {cards.say_day(charge['date'], api_client._today(conv))}"
    if cards.several_cards(conv):
        text += f", on your {cards.describe_card(charge['card'])}"
    return text


def _fields(conv, charge, reason) -> list[tuple[str, str]]:
    return [("charge", _charge_text(conv, charge)), ("reason", reason)]


def _build(conv, charge, reason):
    def build(changed) -> str:
        question = "Shall I raise a dispute for it?"
        if changed == ["reason"]:
            return f"So {REASONS[reason][1]}, then. {question}"
        return f"So that's {_charge_text(conv, charge)}{REASONS[reason][0]}. {question}"

    return build


def done_line(conv, result: dict, reason: str, card: dict) -> str:
    """The design's done line, as data: the model says it exactly, then waits. After an
    unauthorised charge it ends with the block offer, and a yes starts the block on that card."""
    credit = (
        ", and you'll get a temporary credit for the full amount while we look into it"
        if result["provisional_credit"] > 0
        else ""
    )
    line = (
        f"I've raised that dispute{credit}. Your reference is "
        f"{cards.say_reference(result['reference'])}."
    )
    if reason == "unauthorized" and card["status"] != "blocked":
        conv.state.block_offer_card_id = card["id"]
        return (
            f'RAISED. Say exactly: "{line} As someone else has used your card, would you like me '
            'to block it?" Then wait for their answer. A yes → start_report_card with '
            f"card_type='{card['type']}'."
        )
    return f'RAISED. Say exactly: "{line} Is there anything else I can help with?"'


@func_description(
    "Raise a dispute for a recent charge. Call it as soon as you know which charge (and again whenever the charge or reason changes): it raises nothing and returns the readback. Once the caller agrees to the readback question, call it with caller_confirmed='true'."
)
@func_parameter(
    "transaction_id", "The charge's ID from the list, e.g. TXN-005. Empty if unchanged."
)
@func_parameter(
    "reason",
    "unauthorized (they didn't make it), duplicate (charged twice), goods_not_received, incorrect_amount or defective_goods. Empty if it isn't clear yet.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure' or 'sounds good' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, raising that now.", 3), ("Just a moment.", 3)],
)
def file_dispute(
    conv: Conversation,
    flow: Flow,
    transaction_id: str,
    reason: str,
    caller_confirmed: str,
):
    if not cards.verified(conv):
        return cards.gate(conv, "dispute_transaction")
    req = _request(conv)
    if (transaction_id or "").strip():
        req["transaction_id"] = transaction_id.strip().upper()
    reason = str(reason or "").strip().lower()
    if reason and reason not in REASONS:
        conv.state.dispute_request = req
        return (
            f"NOT RAISED: reason must be exactly one of {', '.join(REASONS)}, or empty if it isn't "
            f"clear yet; '{reason}' isn't one. Call again with one of those."
        )
    if reason:
        req["reason"] = reason
    conv.state.dispute_request = req

    charge = {t["id"]: t for t in _charges(conv)}.get(req["transaction_id"])
    if not charge:
        return (
            "NOT RAISED: no recent charge has that ID. Use an ID from the list you were given; if "
            f'theirs isn\'t in it, say: "{OLDER_LINE}" A yes → hand the call off.'
        )
    if charge["id"] in api_client.disputed_transaction_ids(conv):
        return cards.tell("That one's already being looked into.")
    if charge["status"] == "pending":
        conv.write_metric("DISPUTE_PENDING_REFUSED")
        conv.state.block_offer_card_id = charge["card"]["id"]
        req["transaction_id"] = ""
        conv.state.dispute_request = req
        return (
            f'NOT RAISED: pending. Say: "{pending_line(conv)}" A yes → start_report_card with '
            f"card_type='{charge['card']['type']}'; to talk it through, hand the call off."
        )
    window = policy.dispute_window_days(conv)
    if window is not None and _age_days(conv, charge) > window:
        conv.write_metric("DISPUTE_TOO_OLD")
        req["transaction_id"] = ""
        conv.state.dispute_request = req
        return f'NOT RAISED: too old. Say: "{too_old_line(conv, window)}" A yes → hand the call off.'
    if req["reason"] not in REASONS:
        return (
            "NOT RAISED: the reason isn't clear. Ask: \"And what's wrong with it? For example, "
            "you didn't make it, or you were charged twice.\" Then call again with it."
        )

    fields = _fields(conv, charge, req["reason"])
    if not cards.readback_is_current(conv, READBACK_KEY, fields):
        return cards.ask(
            conv,
            READBACK_KEY,
            fields,
            _build(conv, charge, req["reason"]),
            "NOT RAISED YET",
        )
    problem = cards.confirm_problem(conv, READBACK_KEY, caller_confirmed)
    if problem:
        return problem

    try:
        result = api_client.file_dispute(conv, charge, req["reason"])
    except Exception:
        conv.log.error("file_dispute failed", exc_info=True)
        return transfer(conv, "TRANSACTION_DISPUTE")

    conv.state.dispute_ref = result["reference"]
    conv.write_metric("DISPUTE_FILED")
    conv.write_metric("DISPUTE_REASON", req["reason"].upper())
    conv.write_metric("DISPUTE_AMOUNT", str(charge["amount"]))
    conv.state.dispute_request = None
    conv.state.task = ""
    cards.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    return done_line(conv, result, req["reason"], charge["card"])
