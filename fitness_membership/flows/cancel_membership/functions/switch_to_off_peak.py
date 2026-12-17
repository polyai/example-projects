from _gen import *  # <AUTO GENERATED>
from functions import api_client, gym, idnv, membership
from functions.handoff import required_handoff as handoff

ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call switch_to_off_peak again with "
    "caller_confirmed='true'."
)


@func_description(
    "Switch an Anytime member to Off-Peak, when they take that offer instead of cancelling. Call it when they accept, and again once they've said yes to the question."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def switch_to_off_peak(conv: Conversation, flow: Flow, caller_confirmed: str):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "cancel_membership")
    record = membership.member(conv)
    if not record:
        return idnv.require(conv, "cancel_membership")
    if record.get("plan") == "off_peak":
        return "They're on Off-Peak already. Say so, and ask if they'd still like to cancel."
    starts = membership.switch_starts(conv, record)
    if not gym.readback_is_current(conv, membership.SWITCH_KEY, [("switch", starts)]):
        return membership.ask_switch(conv, record)
    question = membership.switch_question(conv, record)
    if not gym.is_true(caller_confirmed):
        return gym.ask_again(question, ON_YES, "switch_to_off_peak")

    try:
        api_client.switch_plan(conv, record["id"], "off_peak", starts)
    except Exception:
        conv.log.error("switch_plan failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't change your plan just now. Let me put you through to the "
            "front desk. One moment please.",
        )
    conv.write_metric("SWITCH_OFF_PEAK_SUCCESSFUL")
    gym.forget_readback(conv, membership.SWITCH_KEY)
    conv.exit_flow()
    return (
        f"SWITCHED: Off-Peak from {gym.say_date(conv, starts)}. Say: \"You're on Off-Peak from "
        f"{gym.say_date(conv, starts)}, and your membership stays open.\" Then ask if there's "
        "anything else; if they ask about the price, answer from the topics."
    )
