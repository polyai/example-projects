from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, membership


@func_description(
    "The caller wants to freeze (pause) their membership, or takes the freeze offered instead of cancelling."
)
@func_parameter(
    "months",
    "How many months, as a digit (1, 2 or 3), if they said. Empty string if not.",
)
def start_freeze(conv: Conversation, months: str):
    conv.write_metric("PRIMARY_INTENT", "FREEZE_MEMBERSHIP")
    conv.state.freeze = {"months": membership.parse_months(months), "done": ""}
    gate = connector_flows.gate(conv, "freeze_membership")
    if gate:
        return gate
    conv.goto_flow("freeze_membership")
    return (
        "The caller is verified. Carry on with the freeze the next instruction gives."
    )
