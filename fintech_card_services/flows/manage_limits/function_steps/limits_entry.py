from _gen import *  # <AUTO GENERATED>
from flows.manage_limits.functions.update_limits import limits_intro
from functions import cards


def limits_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify (strict), then pick the card whose limits to change."""
    gate = cards.gate(conv, "manage_limits")
    if gate:
        return gate

    conv.write_metric("MANAGE_LIMITS_FLOW_INITIATED", write_once=True)
    flow.goto_step("Change Limits", "caller verified")
    conv.state.limits_request = None
    picked = cards.select_card_for_task(conv, "limits")
    if not conv.state.selected_card_id:
        return picked
    return limits_intro(conv)
