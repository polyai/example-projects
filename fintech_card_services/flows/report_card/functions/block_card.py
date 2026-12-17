from _gen import *  # <AUTO GENERATED>
from functions import api_client, cards, policy
from functions.handoff import transfer

READBACK_KEY = "block"
REASONS = ("lost", "stolen", "scam")
FOUND_AFTER_BLOCK = (
    "Found it now → \"I'm afraid a blocked card can't be switched back on, but your new one is "
    'already on its way." (to talk it through, hand the call off).'
)
FRAUD_TEAM_LINE = (
    "I'll put you through to our fraud team now, so they can check your account. One moment, "
    "please."
)


def delivery_time(conv) -> str:
    """The delivery time ('N to M business days') from policy_replacement_card_info; '' when
    blank."""
    return policy.replacement_delivery(conv)


def _names(found: list[dict]) -> str:
    return " and ".join(f"your {cards.describe_card(c)}" for c in found)


def _fields(found: list[dict]) -> list[tuple[str, str]]:
    return [("cards", _names(found))] if found else []


def _build(found: list[dict]):
    def build(changed) -> str:
        if changed:  # a correction: the caller has already heard what a block means
            if len(found) > 1:
                return f"{_names(found)[0].upper()}{_names(found)[1:]}, then. Shall I block both?"
            return f"{_names(found)[0].upper()}{_names(found)[1:]}, then. Shall I block that one?"
        if len(found) > 1:
            return (
                f"So that's {_names(found)}. Once they're blocked they can't be used again, and "
                "we'll send new ones to the address we have for you. Shall I block both now?"
            )
        frozen = (
            ", which is frozen at the moment" if found[0]["status"] == "frozen" else ""
        )
        return (
            f"That's {_names(found)}{frozen}. Once it's blocked it can't be used again, and we'll "
            "send a new one to the address we have for you. Shall I block it now?"
        )

    return build


def block_readback(conv) -> str:
    found = cards.selected_cards(conv)
    return cards.ask(
        conv, READBACK_KEY, _fields(found), _build(found), "NOT BLOCKED YET"
    )


def done_line(conv, found: list[dict]) -> str:
    # With policy_replacement_card_info blank, no delivery time is given or guessed.
    days = delivery_time(conv)
    if len(found) > 1:
        arrive = f"should arrive in {days}" if days else "are on their way"
        return f"I've blocked both cards, and your new ones {arrive}."
    arrive = f"should arrive in {days}" if days else "is on its way"
    return f"I've blocked your {cards.describe_card(found[0])}, and a new one {arrive}."


@func_description(
    "Block the card(s) you read back, once the caller has agreed to the readback question. This can't be undone. Called first, or after a change, it blocks nothing and returns the readback."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure' or 'sounds good' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
@func_parameter(
    "reason",
    "'stolen' if they said it was stolen; 'scam' only if they gave their PIN or card details to someone who contacted them (not for a charge they didn't make); otherwise 'lost'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, blocking that now.", 3), ("Just a moment.", 3)],
)
def block_card(conv: Conversation, flow: Flow, caller_confirmed: str, reason: str):
    if not cards.verified(conv):
        return cards.gate(conv, "report_card")
    conv.state.task = "report"
    found = cards.selected_cards(conv)
    if len(found) == 0:
        card = cards.selected_card(conv)
        if card and card["status"] == "blocked":
            return (
                "ALREADY BLOCKED. Say: \"That card's already blocked, and your new one is on its "
                f'way." {FOUND_AFTER_BLOCK}'
            )
        return cards.select_card_for_task(conv, "report") or block_readback(conv)
    if not cards.readback_is_current(conv, READBACK_KEY, _fields(found)):
        return block_readback(conv)
    reason = str(reason or "").strip().lower()
    if reason not in REASONS:
        return (
            "NOT BLOCKED: reason must be exactly 'lost', 'stolen' or 'scam'; "
            f"'{reason}' isn't one. Work it out from what they've said and call again."
        )
    problem = cards.confirm_problem(conv, READBACK_KEY, caller_confirmed)
    if problem:
        return problem

    try:
        for card in found:
            api_client.block_card(conv, card["id"], reason)
    except Exception:
        conv.log.error("block_card failed", exc_info=True)
        return transfer(conv, "CARD_LOST_STOLEN")

    conv.write_metric("CARD_BLOCKED")
    conv.write_metric("BLOCK_REASON", reason.upper())
    if reason == "stolen":
        conv.write_metric("CARD_STOLEN_REPORTED")
    conv.state.task = ""
    conv.state.both_cards = False
    conv.state.blocked_card_ids = list(conv.state.blocked_card_ids or []) + [
        c["id"] for c in found
    ]
    cards.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    done = done_line(conv, found)
    if reason == "scam":
        # PIN or details given to a scammer: the fraud team checks the account next. The done
        # line is spoken with the transfer, so neither is lost.
        return transfer(conv, "CARD_FRAUD", f"{done} {FRAUD_TEAM_LINE}")
    return (
        f'BLOCKED. Say: "{done} Have you noticed any charges you don\'t recognise?" Yes → '
        f'start_dispute; no → "That\'s good. Is there anything else I can help with?" '
        f"{FOUND_AFTER_BLOCK}"
    )
