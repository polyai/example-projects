from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""One transfer tool: it transfers, or says the team can't be reached. When to call it is prompting."""

from functions.utils import hours_not_to_hand, next_opening, variant_opening_hours

# Destinations in config/handoffs.yaml (tests/test_handoff.py checks they match).
DESTINATIONS = ("CUSTOMER_SERVICE",)
DEFAULT_DESTINATION = "CUSTOMER_SERVICE"
DEFAULT_HANDOFF_UTTERANCE = "I'll put you through to the team now. One moment, please."
CLOSED_LEAD = "I'm sorry, the team isn't available right now."
CLOSED_TAIL = "Is there anything else I can help with in the meantime?"
NO_DESTINATION_LINE = (
    "I'm sorry, I can't put you through to the team on this call. "
    "Is there anything else I can help with?"
)
NO_TRANSFER = "No transfer happened. Keep helping with anything else; don't say you're putting them through."

# The Track Order step transfers these once the caller has checked; they keep their apology.
REASON_LINES = {
    "MISSING_PACKAGE": "I'm sorry. I'll put you through to the team so they can look into it. One moment, please.",
    "MISSING_ITEM": "I'm sorry about that. I'll put you through to the team so they can look into it. One moment, please.",
}


def ooh_utterance(conv) -> str:
    """When the team is closed and the caller needs a person: when they're back (the next
    opening time, not the whole week), then the anything-else question. No transfer, and the
    call carries on."""
    try:
        back = next_opening(conv, variant_opening_hours(conv))
    except Exception as e:
        back = ""
        conv.log.warning("Could not work out the next opening time", error=str(e))
    if back:
        return f"{CLOSED_LEAD} They're back at {back}, so please give us a call then. {CLOSED_TAIL}"
    return f"{CLOSED_LEAD} {hours_not_to_hand(conv)} {CLOSED_TAIL}"


def _configured(conv, destination: str) -> bool:
    handoffs = conv.handoffs
    if not isinstance(handoffs, dict):
        return True
    sip = getattr(handoffs.get(destination), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return bool(number) and number.upper() not in {"N/A", "NA", "-"}


def required_handoff(
    conv: Conversation,
    handoff_reason: str,
    handoff_utterance: str,
    handoff_destination: str,
):
    """The transfer itself. Task tools call this directly when a task needs the team."""
    reason = (handoff_reason or "").strip().upper() or "UNSPECIFIED"
    destination = (handoff_destination or "").strip().upper() or DEFAULT_DESTINATION
    if destination not in DESTINATIONS:
        conv.log.warning(
            "Unknown handoff destination, using default",
            handoff_destination=destination,
            handoff_to=DEFAULT_DESTINATION,
        )
        destination = DEFAULT_DESTINATION
    utterance = handoff_utterance or DEFAULT_HANDOFF_UTTERANCE

    if conv.state.is_ooh:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        return {
            "utterance": ooh_utterance(conv),
            "end_turn": True,
            "content": "The team is closed. " + NO_TRANSFER,
        }
    if not _configured(conv, destination):
        conv.log.warning("No transfer destination configured", handoff_reason=reason)
        return {
            "utterance": NO_DESTINATION_LINE,
            "end_turn": True,
            "content": "There is no one to connect the caller to on this call. "
            + NO_TRANSFER,
        }

    conv.state.handoff_reason = reason
    conv.state.handoff_destination = destination
    conv.write_metric("HANDOFF_REASON", reason)
    conv.write_metric("HANDOFF_TO", destination)

    if conv.env in ("sandbox", "draft"):
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=destination)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=destination, reason=reason, utterance=utterance
    )


@func_description(
    "Transfer the caller to the store's customer service team. When to call it is set out in the human help rules."
)
@func_parameter(
    "reason",
    'Short reason code. Use "speak_to_human" when the caller asked for a person; otherwise what they need, e.g. "COMPLAINT", "WRONG_ITEM", "ORDER_NOT_FOUND", "NON_ENGLISH".',
)
def handoff(conv: Conversation, reason: str):
    code = (reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    return required_handoff(conv, code, REASON_LINES.get(code, ""), DEFAULT_DESTINATION)
