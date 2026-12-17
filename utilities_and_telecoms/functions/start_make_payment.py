import functions.handoff as routing
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, payments


@func_description(
    "Immediately enter requested/accepted account or bill payment, retaining details."
)
@func_parameter(
    "someone_elses_account",
    "true=the caller said the account is someone else's (a parent's, a partner's, a friend's), this turn or earlier in the call; otherwise false.",
)
def start_make_payment(conv: Conversation, someone_elses_account: str):
    conv.write_metric("PRIMARY_INTENT", "MAKE_PAYMENT")
    payment = conv.state.payment
    if isinstance(payment, dict) and payment.get("paid"):
        conv.state.payment = None  # a second payment on the same call starts fresh
    third_party = routing.someone_elses_account_transfer(conv, someone_elses_account)
    if third_party:
        return third_party
    gate = connector_flows.gate(conv, "make_payment")
    if gate:
        return gate
    line = payments.entry_instruction(conv)
    conv.state.entry_said = True  # the flow's entry step says nothing more
    conv.goto_flow("make_payment")
    return line
