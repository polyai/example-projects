from _gen import *  # <AUTO GENERATED>
from flows.report_card.functions.block_card import block_readback
from functions import cards


def report_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify (strict), then pick the card to block (none, one or several)."""
    gate = cards.gate(conv, "report_card")
    if gate:
        return gate

    conv.write_metric("REPORT_CARD_FLOW_INITIATED", write_once=True)
    flow.goto_step("Report Card", "caller verified")
    picked = cards.select_card_for_task(conv, "report")
    if not conv.state.selected_card_id:
        return picked
    return block_readback(conv)
