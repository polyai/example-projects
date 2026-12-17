"""End-of-call processing.

Writes a handoff summary (if a transfer occurred) from what the tools recorded on this call,
never from the transcript, and records final metrics for analytics.
"""

from _gen import *  # <AUTO GENERATED>
from functions import idnv

TASK_NAMES = {
    "report_card": "block a lost, stolen or compromised card",
    "freeze_card": "freeze or unfreeze a card",
    "dispute_transaction": "dispute a charge",
    "activate_card": "activate a card",
    "manage_limits": "check or change spending limits",
    "check_cards": "check a declined card",
}


def handoff_summary(conv) -> str:
    """2-4 short points for the agent picking up the call, '/n'-separated."""
    st = conv.state
    points = [f"Transferred for {str(st.handoff_reason).replace('_', ' ').lower()}"]
    task = TASK_NAMES.get(str(st.task_flow or ""))
    if task:
        points.append(f"Called to {task}")
    points.append(
        "Identity confirmed (phone, date of birth, member ID)"
        if idnv.is_verified(conv, idnv.STRICT)
        else "Identity not confirmed"
    )
    blocked = st.blocked_card_ids if isinstance(st.blocked_card_ids, list) else []
    if blocked:
        points.append(
            f"Blocked {len(blocked)} card{'s' if len(blocked) > 1 else ''} this call"
        )
    if st.dispute_ref:
        points.append(f"Dispute raised, reference {st.dispute_ref}")
    return "/n".join(points[:4])


def generate_handoff_reason_summary(conv: Conversation):
    if not conv.state.handoff_reason:
        return
    try:
        conv.state.handoff_reason_summary = handoff_summary(conv)
        conv.log.info(
            "Handoff summary written", summary=conv.state.handoff_reason_summary
        )
    except Exception as e:
        conv.log.warning("Failed to write handoff summary", error=str(e))


def end_function(conv: Conversation):
    generate_handoff_reason_summary(conv)

    flow_name = conv.current_flow
    step_name = conv.current_step
    last_qa_value = next(
        (m.value for m in reversed(conv.metric_events) if m.name == "QA"), None
    )
    if flow_name and step_name:
        conv.write_metric("LAST_EVENT_TYPE", flow_name)
        conv.write_metric("LAST_EVENT", flow_name + " | " + step_name)
    elif last_qa_value:
        conv.write_metric("LAST_EVENT_TYPE", "QA")
        conv.write_metric("LAST_EVENT", last_qa_value)

    conv.write_metric(
        "SPEAK_TO_ATTEMPTS",
        conv.state.speak_to_attempts if conv.state.speak_to_attempts else 0,
    )
