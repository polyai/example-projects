from _gen import *  # <AUTO GENERATED>
from functions import cards

ACTIONS = ("freeze", "unfreeze")


@func_description(
    "The caller wants to freeze, lock, pause or put a hold on a card, or unfreeze, unlock or turn a card back on. Not for a card that's lost for good or stolen: that's start_report_card. A freeze for a stolen or compromised card: first recommend a block, once (the freeze topic's line)."
)
@func_parameter(
    "card_type",
    "Exactly 'debit' or 'credit' if the caller has said which card, else empty.",
)
@func_parameter(
    "action",
    "'freeze' to freeze, lock or pause a card; 'unfreeze' to unfreeze, unlock or turn it back on.",
)
def start_freeze_card(conv: Conversation, card_type: str, action: str):
    action = str(action or "").strip().lower()
    if action not in ACTIONS:
        return (
            "NOT STARTED: action must be exactly 'freeze' or 'unfreeze'; "
            f"'{action}' isn't one. Call again with one of those."
        )
    kind, problem = cards.card_kind(card_type)
    if problem:
        return problem
    unfreeze = action == "unfreeze"
    conv.state.freeze_action = action
    conv.state.requested_card_type = kind
    conv.write_metric("PRIMARY_INTENT", "UNFREEZE_CARD" if unfreeze else "FREEZE_CARD")
    conv.state.task_flow = "freeze_card"
    gate = cards.gate(conv, "freeze_card")
    if gate:
        return gate
    conv.goto_flow("freeze_card")
