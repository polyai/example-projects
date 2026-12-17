"""End-of-call processing.

Writes a handoff summary (if a transfer occurred) from what the tools recorded on this call,
never from the transcript, and records final metrics for analytics.
"""

from _gen import *  # <AUTO GENERATED>
from functions import billing, idnv


def handoff_summary(conv) -> str:
    """2-4 short points for the agent picking up the call, '/n'-separated."""
    st = conv.state
    points = [f"Transferred for {str(st.handoff_reason).replace('_', ' ').lower()}"]
    points.append(
        "Identity confirmed (phone, date of birth, account number)"
        if idnv.is_verified(conv, idnv.STRICT)
        else "Identity not confirmed"
    )
    p = st.payment if isinstance(st.payment, dict) else {}
    if p.get("paid"):
        points.append(f"Paid {st.last_transaction_summary}, confirmation {p['paid']}")
    elif p.get("amount"):
        method = (
            billing.say_method(p["method"]) if p.get("method") else "no method chosen"
        )
        points.append(f"Payment not made: {billing.say_money(p['amount'])}, {method}")
    elif st.balance_heard:
        points.append("Heard their balance")
    sent = st.sms_sent if isinstance(st.sms_sent, list) else []
    if sent:
        points.append("Texted: " + ", ".join(sent))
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
    # Generate handoff summary if the call was transferred
    generate_handoff_reason_summary(conv)

    # Record which flow/step or FAQ was active at end of call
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

    # Speak-to attempts counter
    conv.write_metric(
        "SPEAK_TO_ATTEMPTS",
        conv.state.speak_to_attempts if conv.state.speak_to_attempts else 0,
    )
