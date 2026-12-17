from _gen import *  # <AUTO GENERATED>
from functions import api_client, gym, idnv, membership
from functions.handoff import required_handoff as handoff

ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call cancel_membership again with "
    "caller_confirmed='true'."
)


@func_description(
    "Cancel the member's membership. Call it when they decline the offer or still want to cancel, and again once they've said yes to the question."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, one moment.", 3), ("Just a moment.", 3)],
)
def cancel_membership(conv: Conversation, flow: Flow, caller_confirmed: str):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "cancel_membership")
    record = membership.member(conv)
    if not record:
        return idnv.require(conv, "cancel_membership")
    if record.get("status") == "cancelled":
        until = gym.say_date(conv, record["access_until"])
        return (
            f"Already cancelled; don't cancel again. Say their access lasts until {until}, then "
            "ask if there's anything else."
        )
    until = membership.access_until(conv, record)
    if not gym.readback_is_current(conv, membership.CANCEL_KEY, [("cancel", until)]):
        return membership.ask_cancel(conv, record)
    question = membership.cancel_question(conv, record)
    if not gym.is_true(caller_confirmed):
        return gym.ask_again(question, ON_YES, "cancel_membership")

    try:
        api_client.cancel_membership(conv, record["id"], until)
    except Exception:
        conv.log.error("cancel_membership failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't cancel that just now. Let me put you through to the front "
            "desk. One moment please.",
        )
    conv.write_metric("CANCEL_SUCCESSFUL")
    gym.forget_readback(conv, membership.CANCEL_KEY)
    conv.exit_flow()
    return (
        f'CANCELLED: access until {gym.say_date(conv, until)}. Say: "Your membership is '
        f"cancelled, and you'll have access until {gym.say_date(conv, until)}.\" Then ask if "
        "there's anything else. Never ask why."
    )
