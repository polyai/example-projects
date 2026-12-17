from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, idnv, policy, visits
from functions.handoff import required_handoff as handoff
from functions.utils import hours_until

READBACK_KEY = "cancel"


def _fields(conv, visit) -> list[tuple[str, str]]:
    if not visit:
        return [("visit", "")]
    return [("visit", f"{visit['id']} {visit['date']} {visit['start']}")]


def fee_sentence(conv, visit: dict) -> str:
    """The fee sentence, decided in code from policy_cancellation_notice and
    policy_cancellation_fee: only when the visit starts inside the notice and there's a fee.
    "" otherwise."""
    return policy.late_fee_sentence(conv, hours_until(conv, visit), "cancellation")


def cancel_question(conv, visit: dict) -> str:
    """The readback and its question, with the fee sentence when the policy applies."""
    said = f"You've got {visits.describe_visit(visit, conv)}."
    fee = fee_sentence(conv, visit)
    if fee:
        return f"{said} {fee} Shall I still cancel it for you?"
    return f"{said} Shall I cancel that for you?"


def cancel_readback(conv) -> str:
    """The cancellation readback: the whole visit, the fee sentence when the policy charges one
    at this notice, then the question."""
    visit = visits.selected_visit(conv)
    visits.readback_text(conv, READBACK_KEY, _fields(conv, visit))
    question = cancel_question(conv, visit)
    visits.mark_question(conv, READBACK_KEY, question)  # asked again every time
    return (
        f'NOT CANCELLED YET. Say exactly: "{question}" Then wait.\n\n'
        + visits.call_state(
            conv,
            ["Task: cancel a visit", f"Visit: {visits.describe_visit(visit, conv)}"],
            "Wait for the caller's answer to cancelling it.",
        )
    )


@func_description("Cancel only after agreement to this tool’s cancellation readback.")
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure', 'yes please' or 'go on' to that question is agreement; an answer to something else, a question back or real hesitation is not. Otherwise 'false'.",
)
@func_parameter("reason", "Reason only if volunteered.")
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Cancelling that for you now.", 3), ("Nearly there.", 3)],
)
def cancel_visit(conv: Conversation, flow: Flow, caller_confirmed: str, reason: str):
    if not idnv.is_verified(conv):
        return connector_flows.gate(conv, "cancel_appointment")
    off = connector_flows.switched_off(conv, "cancel_appointment")
    if off:
        return off
    visit = visits.selected_visit(conv)
    if not visit:
        return (
            "NOT CANCELLED: first find out which visit they want to cancel, then call "
            "choose_visit with its date."
        )
    if not visits.readback_is_current(conv, READBACK_KEY, _fields(conv, visit)):
        return cancel_readback(conv)
    if str(caller_confirmed).strip().lower() != "true":
        return visits.ask_again(conv, READBACK_KEY, cancel_question(conv, visit))

    try:
        api_client.cancel_appointment(conv, visit["id"], (reason or "").strip())
    except Exception:
        conv.log.error("cancel_appointment failed", exc_info=True)
        return handoff(
            conv,
            "CANCEL_APPOINTMENT_FAIL",
            "I'm sorry, I couldn't cancel that just now. Let me put you through to the team, who "
            "can. One moment, please.",
            "CUSTOMER_CARE",
        )

    if reason and reason.strip():
        conv.write_metric("CANCEL_REASON", reason.strip()[:100])
    conv.write_metric("CANCEL_APPOINTMENT_FLOW_SUCCESSFUL")
    day = visits.short_day(visit["date"], visits.today(conv))
    conv.state.selected_appointment_id = ""
    conv.state.task = ""
    visits.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    return visits.say_then_wait(
        "CANCELLED",
        f"I've cancelled your visit for {day}. Is there anything else I can help with?",
    )
