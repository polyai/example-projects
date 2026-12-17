import functions.handoff as routing
from _gen import *  # <AUTO GENERATED>
from functions import billing, connector_flows


@func_description(
    "Immediately enter the utility account balance or due-date lookup, retaining details."
)
@func_parameter(
    "someone_elses_account",
    "true=the caller said the account is someone else's (a parent's, a partner's, a friend's), this turn or earlier in the call; otherwise false.",
)
def start_check_balance(conv: Conversation, someone_elses_account: str):
    conv.write_metric("PRIMARY_INTENT", "CHECK_BALANCE")
    third_party = routing.someone_elses_account_transfer(conv, someone_elses_account)
    if third_party:
        return third_party
    gate = connector_flows.gate(conv, "account_balance")
    if gate:
        return gate
    acct = billing.verified_account(conv)
    conv.write_metric("BALANCE_GIVEN")
    line = billing.balance_instruction(conv, acct)
    conv.state.entry_said = True  # the flow's entry step says nothing more
    conv.goto_flow("account_balance")
    return line
