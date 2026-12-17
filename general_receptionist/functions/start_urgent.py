from _gen import *  # <AUTO GENERATED>
from functions import messages, urgent


@func_description(
    "Something urgent: danger at or near the business (fire, smoke, a gas smell, a break-in, anyone hurt), something needed within 24 hours that has gone wrong or isn't ready (an order, a job, a booking), or someone waiting at a closed door (a delivery, a contractor, a customer with a booking). For danger, call it at once, before you say anything; it gives you the safety line to say first."
)
@func_parameter(
    "situation",
    "One of: premises_emergency (fire, smoke, a gas smell, a break-in, anyone hurt), needed_within_24_hours (an order, job or booking needed within 24 hours that has gone wrong or isn't ready), someone_waiting (someone at a closed door), not_urgent (billing, an invoice, a refund, a payment or a complaint with no 24-hour deadline).",
)
@func_parameter(
    "details", "What's happening, briefly, in the caller's words. Empty if not said."
)
@func_parameter(
    "gas_smell",
    "'true' only if the caller smells gas at or near the premises (a gas station or a gas bill is not a gas smell). Otherwise 'false'.",
)
def start_urgent(conv: Conversation, situation: str, details: str, gas_smell: str):
    kind = urgent.situation_of(situation)
    if not kind:
        return urgent.BAD_SITUATION
    gas = str(gas_smell or "").strip().lower()
    if gas not in ("", "true", "false"):
        return "gas_smell must be 'true' or 'false'. Call start_urgent again with one of those."
    if kind == urgent.NOT_URGENT:
        # Billing and complaints with no 24-hour deadline are a message for the owner.
        conv.write_metric("NOT_URGENT", kind or "other")
        started = messages.start(conv, "owner", " ".join(str(details or "").split()))
        if not isinstance(started, str):
            return started
        return (
            "NOT URGENT: billing, refunds and complaints with no 24-hour deadline are a message "
            "for the owner. Don't say anything was flagged.\n\n" + started
        )
    return urgent.start(conv, kind, details, gas == "true")
