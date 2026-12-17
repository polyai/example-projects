from _gen import *  # <AUTO GENERATED>
from flows.dispute_transaction.functions.file_dispute import recent_charges_text
from functions import cards


def dispute_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify (strict), then give the agent the recent charges on every card."""
    gate = cards.gate(conv, "dispute_transaction")
    if gate:
        return gate

    conv.write_metric("DISPUTE_FLOW_INITIATED", write_once=True)
    flow.goto_step("Dispute Charge", "caller verified")
    conv.state.task = "dispute"
    conv.state.dispute_request = None
    charges = recent_charges_text(conv)
    if not charges:
        return (
            "Say: \"I can't see any recent charges on your cards. Our disputes team can look "
            'further back. Shall I put you through?" A yes → hand the call off.'
        )
    return (
        f"Recent charges, newest first, in pairs (IDs are for you only): {charges}.\n"
        "Described already → call file_dispute with its ID and their reason now. Otherwise ask: "
        '"Which charge is it? The shop, the amount, or roughly when is fine." Not sure → read out '
        'the first pair ("The latest ones on your debit card are … Does either of those look '
        'wrong?"), then the next.'
    )
