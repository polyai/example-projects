from _gen import *  # <AUTO GENERATED>
from flows.freeze_card.functions.freeze_card import freeze_readback
from functions import cards


def freeze_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify (strict), then pick the card to freeze or unfreeze."""
    gate = cards.gate(conv, "freeze_card")
    if gate:
        return gate

    task = "unfreeze" if conv.state.freeze_action == "unfreeze" else "freeze"
    conv.write_metric("FREEZE_CARD_FLOW_INITIATED", write_once=True)
    flow.goto_step("Freeze Card", "caller verified")
    picked = cards.select_card_for_task(conv, task)
    if not conv.state.selected_card_id:
        return picked
    return freeze_readback(conv)
