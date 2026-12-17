from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, follow_ups


@func_description(
    "The caller isn't ready for a quote today and wants a licensed agent to get in touch later: around their renewal, after a move, next month. Not for a quote now (start_quote)."
)
@func_parameter(
    "line",
    "The kind of insurance: one of auto, home, renters, life, business, other. Empty if they haven't said.",
)
@func_parameter(
    "when",
    "When they'd like to be contacted, as a phrase that reads after 'a licensed agent will get in touch', e.g. 'around March', 'a month before your renewal'. Empty if they haven't said.",
)
def start_follow_up(conv: Conversation, line: str, when: str):
    conv.write_metric("PRIMARY_INTENT", "FOLLOW_UP")
    off = connector_flows.gate(conv, "follow_up")
    if off:
        return off
    f = follow_ups.follow_up(conv)
    if conv.current_flow != "follow_up" or f["saved"]:
        f = follow_ups.new_follow_up()
    follow_ups.take(conv, f, line, when, "", "", "")
    follow_ups.save(conv, f)
    conv.goto_flow("follow_up")
    gap = follow_ups.missing(f)
    ask = (
        f"Ask for {gap}."
        if gap
        else "Call save_follow_up now to get the question to ask."
    )
    return (
        f"{ask} Never give a price, and never say when exactly anyone will call.\n\n"
        f"{follow_ups.follow_up_state(conv)}"
    )
