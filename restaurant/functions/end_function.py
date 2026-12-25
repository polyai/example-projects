import re

from _gen import *  # <AUTO GENERATED>
from functions.util_functions import PAYMENT_POLICIES


def end_function(conv: Conversation):
    # Last event metrics - track where the call ended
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

    # Check if user abandoned after being presented with a payment requirement: finalize_booking
    # clears cancellation_type once the slot is booked.
    if conv.state.get("cancellation_type") in PAYMENT_POLICIES:
        conv.write_metric("ABANDON_AFTER_CC_HOLD")

    for turn in conv.history:
        if turn.role == "agent" and re.search(
            r"\b(?:would you like me to (?:send you|text you)|i(?:'ll| will) (?:send|text)|can send you|can text you|could you.*(?:send|text)|if you'd like, i can (?:send|text))\b.*?\b(?:sms|text)\b",
            turn.text,
            flags=re.IGNORECASE,
        ):
            conv.write_metric("SMS_OFFERED", write_once=True)
            break

    # Cross-sell summary metrics
    checked = conv.state.get("cross_sell_checked_sites") or []
    if conv.state.get("cross_sell_original_variant") and checked:
        conv.write_metric("CROSS_SELL_SITES_CHECKED", len(checked))
