from _gen import *  # <AUTO GENERATED>
from functions import cards


@func_description(
    "The caller doesn't recognise a charge, was charged wrongly, or wants to dispute a transaction."
)
def start_dispute(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "DISPUTE_TRANSACTION")
    conv.state.task_flow = "dispute_transaction"
    gate = cards.gate(conv, "dispute_transaction")
    if gate:
        return gate
    conv.goto_flow("dispute_transaction")
