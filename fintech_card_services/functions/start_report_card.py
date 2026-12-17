from _gen import *  # <AUTO GENERATED>
from functions import cards


@func_description(
    "The caller has lost a card, had it stolen, its details are compromised, or they want it blocked. Call it even if they're also giving details; never ask about a freeze first. Not for a freeze: that's start_freeze_card. Only when it isn't clear the card is gone ('I can't find my card', 'can you stop my card?'), call neither tool yet: ask 'Would you like me to freeze it for now, in case it turns up, or block it for good and send you a new one?' If they then find it, say nothing's frozen or blocked, so they can keep using it."
)
@func_parameter(
    "card_type",
    "Exactly 'debit' or 'credit' if the caller has said which card; 'both' if every card is gone (e.g. 'my wallet's gone'); else empty.",
)
def start_report_card(conv: Conversation, card_type: str):
    kind, problem = cards.card_kind(card_type, allow_both=True)
    if problem:
        return problem
    conv.state.requested_card_type = kind
    conv.write_metric("PRIMARY_INTENT", "REPORT_CARD")
    conv.state.task_flow = "report_card"
    gate = cards.gate(conv, "report_card")
    if gate:
        return gate
    conv.goto_flow("report_card")
