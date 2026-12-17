from _gen import *  # <AUTO GENERATED>
from functions import api_client, gym, idnv, membership, policy
from functions.handoff import required_handoff as handoff

ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call freeze_membership again with "
    "caller_confirmed='true'."
)


@func_description(
    "Freeze the member's membership. Call it whenever the caller says how many months, and again once they've said yes to the question. The freeze rules are checked here."
)
@func_parameter(
    "months",
    "How many months the caller wants to freeze for, as a digit: 1, 2 or 3. Empty string if they haven't said.",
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
def freeze_membership(
    conv: Conversation, flow: Flow, months: str, caller_confirmed: str
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "freeze_membership")
    req = membership.freeze_request(conv)
    if req["done"]:
        return f"Already frozen; don't freeze it again. Say: \"{req['done']}\" Then ask if there's anything else."
    record = membership.member(conv)
    if not record:
        return idnv.require(conv, "freeze_membership")
    stopped = membership.not_active_line(conv, record)
    if stopped:
        return f"{stopped} Then ask if there's anything else."
    said = membership.parse_months(months)
    if str(months or "").strip() and not said:
        return (
            "months must be a whole number as digits, e.g. '2'. Ask how many months they'd like, "
            "then call freeze_membership again."
        )
    if said:
        req["months"] = said
    conv.state.freeze = req
    n = req["months"]
    problem = membership.freeze_problem(conv, record, n)
    if problem:
        return (
            problem
            + "\n\n"
            + membership.freeze_state(conv, n, "Wait for their answer.")
        )

    fields = membership.freeze_fields(conv, record, n)
    if not gym.readback_is_current(conv, membership.FREEZE_KEY, fields):
        return membership.ask_freeze(conv, record, n)
    question = membership.freeze_question(conv, record, n)
    if not gym.is_true(caller_confirmed):
        return gym.ask_again(question, ON_YES, "freeze_membership")

    starts, resumes = membership.freeze_dates(conv, record, n)
    try:
        api_client.freeze_membership(conv, record["id"], n, starts, resumes)
    except Exception:
        conv.log.error("freeze_membership failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't freeze that just now. Let me put you through to the front "
            "desk. One moment please.",
        )
    conv.write_metric("FREEZE_SUCCESSFUL", str(n))
    gym.forget_readback(conv, membership.FREEZE_KEY)
    fee = policy.freeze_fee_words(conv)
    done = (
        f"Your membership is frozen from {gym.say_date(conv, starts)}{', ' + fee if fee else ''}, "
        f"and billing resumes on {gym.say_date(conv, resumes)}."
    )
    req["done"] = done
    conv.state.freeze = req
    conv.exit_flow()
    return (
        f"FROZEN: Say: \"{done}\" Then ask if there's anything else. Don't repeat the details "
        "unless asked."
    )
