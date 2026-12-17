from _gen import *  # <AUTO GENERATED>
from functions import cards


def next_for_task(conv) -> str:
    """What to say once the card for the current task is known."""
    task = conv.state.task
    if task == "activate":
        from flows.activate_card.functions.activate_card import activate_readback

        return activate_readback(conv)
    if task == "report":
        from flows.report_card.functions.block_card import block_readback

        return block_readback(conv)
    if task == "limits":
        from flows.manage_limits.functions.update_limits import limits_intro

        return limits_intro(conv)
    if task in ("freeze", "unfreeze"):
        from flows.freeze_card.functions.freeze_card import freeze_readback

        return freeze_readback(conv)
    card = cards.selected_card(conv)
    if task == "check":
        return cards.card_status_instruction(conv, card)
    return f"They mean their {cards.describe_card(card)}. Ask how you can help with it."


@func_description(
    "The caller has said which of their cards they mean (by type, last four digits, or both). Only once they are verified."
)
@func_parameter(
    "card_type",
    "'debit' or 'credit' if they said; 'both' if they want both cards blocked (or their whole wallet's gone); else an empty string.",
)
@func_parameter(
    "last_four",
    "The last four digits they said, as digits, e.g. '7821'. Empty string if not said.",
)
def choose_card(conv: Conversation, card_type: str, last_four: str):
    if not cards.verified(conv):
        return cards.gate(conv, conv.state.task_flow or "")
    card, problem = cards.choose(conv, card_type, last_four)
    if not card:
        return problem
    return next_for_task(conv)
