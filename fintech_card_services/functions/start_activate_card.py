from _gen import *  # <AUTO GENERATED>
from functions import cards


@func_description("The caller wants to activate a card (a new or replacement card).")
@func_parameter(
    "card_type",
    "Exactly 'debit' or 'credit' if the caller has said which card, else empty.",
)
def start_activate_card(conv: Conversation, card_type: str):
    kind, problem = cards.card_kind(card_type)
    if problem:
        return problem
    conv.state.requested_card_type = kind
    conv.write_metric("PRIMARY_INTENT", "ACTIVATE_CARD")
    conv.state.task_flow = "activate_card"
    gate = cards.gate(conv, "activate_card")
    if gate:
        return gate
    conv.goto_flow("activate_card")
