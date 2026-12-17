from _gen import *  # <AUTO GENERATED>
from functions import cards


@func_description(
    "The caller's card was declined, or they want to know whether a card is working."
)
@func_parameter(
    "card_type",
    "Exactly 'debit' or 'credit' if the caller has said which card, else empty.",
)
def start_check_cards(conv: Conversation, card_type: str):
    kind, problem = cards.card_kind(card_type)
    if problem:
        return problem
    conv.state.requested_card_type = kind
    conv.write_metric("PRIMARY_INTENT", "CHECK_CARDS")
    conv.state.task_flow = "check_cards"
    gate = cards.gate(conv, "check_cards")
    if gate:
        return gate
    if conv.current_flow:  # leave the task the caller switched away from
        conv.exit_flow()
    picked = cards.select_card_for_task(conv, "check")
    card = cards.selected_card(conv)
    return cards.card_status_instruction(conv, card) if card else picked
