from _gen import *  # <AUTO GENERATED>
from functions import api_client, cards
from functions.handoff import transfer

READBACK_KEY = "freeze"


def fields(card) -> list[tuple[str, str]]:
    return [("card", cards.describe_card(card))] if card else []


def _build(conv, card, task: str):
    def build(changed) -> str:
        described = cards.describe_card(card)
        if task == "unfreeze" and conv.state.declined_card_id == card["id"]:
            return f"Your {described} is frozen, which is why it was declined. Shall I unfreeze it now?"
        if task == "unfreeze":
            return f"Your {described} is frozen at the moment. Shall I unfreeze it now?"
        if changed:
            return f"Your {described}, then. Shall I freeze that one?"
        return (
            f"That's your {described}. While it's frozen it can't be used, and you can unfreeze "
            "it whenever you like. Shall I freeze it now?"
        )

    return build


def freeze_readback(conv) -> str:
    """The readback for the current task (freeze or unfreeze) and the selected card."""
    card = cards.selected_card(conv)
    task = conv.state.task if conv.state.task in ("freeze", "unfreeze") else "freeze"
    outcome = "NOT UNFROZEN YET" if task == "unfreeze" else "NOT FROZEN YET"
    return cards.ask(
        conv, READBACK_KEY, fields(card), _build(conv, card, task), outcome
    )


def change(conv, task: str, caller_confirmed: str):
    """The freeze or unfreeze write: the selected card, read back, agreed in a later turn."""
    if not cards.verified(conv):
        return cards.gate(conv, "freeze_card")
    if conv.state.task != task:
        conv.state.freeze_action = task
        return cards.select_card_for_task(conv, task) or freeze_readback(conv)
    card = cards.selected_card(conv)
    if not card:
        return cards.select_card_for_task(conv, task) or freeze_readback(conv)
    if not cards.ELIGIBLE[task](card):
        line = (
            cards.NOT_ELIGIBLE[task]
            .get(card["status"], "")
            .format(card=cards.describe_card(card))
        )
        return cards.tell(line)
    if not cards.readback_is_current(conv, READBACK_KEY, fields(card)):
        return freeze_readback(conv)
    problem = cards.confirm_problem(conv, READBACK_KEY, caller_confirmed)
    if problem:
        return problem

    try:
        if task == "freeze":
            api_client.freeze_card(conv, card["id"])
        else:
            api_client.unfreeze_card(conv, card["id"])
    except Exception:
        conv.log.error(f"{task}_card failed", exc_info=True)
        return transfer(conv, "CARD_LOST_STOLEN")

    conv.write_metric("CARD_FROZEN" if task == "freeze" else "CARD_UNFROZEN")
    conv.state.task = ""
    cards.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    described = cards.describe_card(card)
    if task == "freeze":
        # "Actually, it's gone": a block on this call starts from this card.
        conv.state.block_offer_card_id = card["id"]
        return (
            f"FROZEN. Say: \"I've frozen your {described}. If it turns up, just call us and we can "
            'unfreeze it. Is there anything else I can help with?"'
        )
    return (
        f"UNFROZEN. Say: \"I've unfrozen your {described}, so it's ready to use again. Is there "
        'anything else I can help with?"'
    )


@func_description(
    "Freeze the card you read back, once the caller has agreed to the readback question. Called first, or after a change of card, it freezes nothing and returns the readback."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure' or 'sounds good' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, freezing that now.", 3), ("Just a moment.", 3)],
)
def freeze_card(conv: Conversation, flow: Flow, caller_confirmed: str):
    return change(conv, "freeze", caller_confirmed)
