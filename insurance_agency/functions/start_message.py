from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, messages


@func_description(
    "Take a message for the agency's team: coverage, deductible, fault or premium questions, the status of an existing claim, billing or policy changes, another driver or anyone asking about someone else's insurance, a caller whose details couldn't be confirmed, a question about a quote already given, or anything else you can't do. Never for a new claim: use start_claim."
)
@func_parameter(
    "topic",
    "One of: unverified, coverage_question, claim_status, third_party, billing_or_change, quote_follow_up, other.",
)
@func_parameter("details", "What the message is about, briefly, in the caller's words.")
def start_message(conv: Conversation, topic: str, details: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message")
    if off:
        return off
    t = str(topic or "").strip().lower()
    t = t if t in messages.TOPICS else "other"
    current = messages.message(conv)
    if conv.current_flow == "take_message" and not current["saved"]:
        current["topic"] = t
        if str(details or "").strip():
            current["details"] = " ".join(str(details).split())
        messages.save(conv, current)
        return f"Carry on with the message.\n\n{messages.message_state(conv)}"
    msg = messages.prepare(conv, t, details)
    conv.goto_flow("take_message")
    lead = ""
    if t == "third_party":
        lead = (
            f'Say: "{messages.PRIVACY_LINE}" Confirm nothing about anyone they named, including '
            "whether they are insured with us, and never use the word 'client'. "
        )
    elif t == "coverage_question":
        lead = (
            "Say only the insurance company's adjuster or a licensed agent can answer that, and "
            "that you can pass a message to our team. "
        )
    gap = messages.missing(msg)
    ask = (
        f"Ask for {gap}."
        if gap
        else "Call take_message now to get the question to ask."
    )
    return (
        f"{lead}{ask} Never promise a callback or say when anyone will reply.\n\n"
        f"{messages.message_state(conv)}"
    )
