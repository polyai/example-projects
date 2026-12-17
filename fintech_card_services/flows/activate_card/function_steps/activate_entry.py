from _gen import *  # <AUTO GENERATED>
from flows.activate_card.functions.activate_card import activate_readback
from functions import cards


def activate_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify (strict), then pick the card to activate (none, one or several)."""
    gate = cards.gate(conv, "activate_card")
    if gate:
        return gate

    conv.write_metric("ACTIVATE_CARD_FLOW_INITIATED", write_once=True)
    flow.goto_step("Activate Card", "caller verified")
    picked = cards.select_card_for_task(conv, "activate")
    if not conv.state.selected_card_id:
        return picked
    return activate_readback(conv)
