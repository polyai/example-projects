import functions.handoff as routing
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, moves


@func_description(
    "Immediately enter a home move (moving out, moving house), retaining details."
)
@func_parameter(
    "someone_elses_account",
    "true=the caller said the account is someone else's (a parent's, a partner's, a friend's), this turn or earlier in the call; otherwise false.",
)
def start_moving_home(conv: Conversation, someone_elses_account: str):
    conv.write_metric("PRIMARY_INTENT", "MOVING_HOME")
    third_party = routing.someone_elses_account_transfer(conv, someone_elses_account)
    if third_party:
        return third_party
    gate = connector_flows.gate(conv, "moving_home")
    if gate:
        return gate
    line = moves.entry_instruction(conv)
    conv.state.entry_said = True  # the flow's entry step says nothing more
    conv.goto_flow("moving_home")
    return line
