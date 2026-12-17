from _gen import *  # <AUTO GENERATED>
from functions import cards


@func_description(
    "The caller wants to check or change a card's spending limits (daily or per purchase). If they say 'credit limit', first ask 'Do you mean how much you can spend with the card each day, or the credit limit on your account?' The account's credit limit isn't this tool: per the card facts."
)
@func_parameter(
    "card_type",
    "Exactly 'debit' or 'credit' if the caller has said which card, else empty.",
)
def start_manage_limits(conv: Conversation, card_type: str):
    kind, problem = cards.card_kind(card_type)
    if problem:
        return problem
    conv.state.requested_card_type = kind
    conv.write_metric("PRIMARY_INTENT", "MANAGE_LIMITS")
    conv.state.task_flow = "manage_limits"
    gate = cards.gate(conv, "manage_limits")
    if gate:
        return gate
    conv.goto_flow("manage_limits")
