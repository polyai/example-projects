from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to CUSTOMER_CARE, SALES, BILLING and EMERGENCY, which reasons don't
# do in V1: platform reasons send every handoff to the default destination until per-department
# reasons are added. Its opening-hours and transfer checks only apply when it is used. To restore
# the routing, reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding
# lines) and set the reasons it replaces to not offered on calls, so the agent doesn't get two
# ways to transfer.
"""One transfer tool. When to call it is prompting (rules.txt # Human help); this just transfers.

Task tools that must hand the call over (hazards, API failures, new customers) call
required_handoff with their own reason, line and queue.
"""

import re

from functions.utils import next_opening, variant_attr

DEFAULT_DESTINATION = "CUSTOMER_CARE"
EMERGENCY = "EMERGENCY"

DEFAULT_HANDOFF_UTTERANCE = "Let me put you through to the team. One moment, please."

# Reasons that go to a queue other than customer care. Anything else goes to customer care.
REASON_DESTINATIONS = {
    "BILLING_QUESTION": "BILLING",
    "REFUND_REQUEST": "BILLING",
    "NEW_CUSTOMER": "SALES",
    "SERVICE-QUOTE": "SALES",
    "LOCATIONS_FAQ": "SALES",
    "VISIT_INTERVALS": "SALES",
}

# Lines other than the default, said as the transfer starts.
REASON_UTTERANCES = {
    "SPANISH_LANGUAGE": "Un momento, por favor. One moment, please.",
    "CALL_BACK": "Thanks for calling us back. Let me put you through. One moment, please.",
    "NEW_CUSTOMER": "Welcome! Let me put you through to our team, who'll get you set up. One "
    "moment, please.",
}

NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, and keep helping with anything else."
)
NO_NUMBER_SPANISH = "Lo siento, no puedo transferirle en esta llamada."


# Where a transfer line starts promising the transfer.
LEAD_CUT = re.compile(
    r",? (?:so |and )?I'(?:ll|m going to|d like to) put you through|\s(?:I'll|Let me) put you "
    r"through|\sI'm putting you through",
    re.IGNORECASE,
)
FILLER = {"of course", "no problem", "sure", "okay"}


def transfer_lead(line: str) -> str:
    """What a transfer line says before it promises the transfer (an apology, or what went
    wrong), for when there's no one to put the caller through to. '' when that is only a filler
    or it names a colleague or team the caller won't reach."""
    lead = LEAD_CUT.split(f" {line or ''}".rstrip(), maxsplit=1)[0].strip()
    sentences = re.split(r"(?<=[.!?])\s+", lead)
    kept = [
        s
        for s in sentences
        if s and not re.search(r"colleague|team|one moment", s, re.IGNORECASE)
    ]
    text = " ".join(kept).rstrip(",")
    if text and text[-1] not in ".!?":
        text += "."
    return "" if text.rstrip(".!?").lower() in FILLER | {""} else text


def no_number_reply(conv, reason: str, line: str = "") -> str:
    """No transfer: what the line said before the transfer, then "can't connect", then our phone
    number when the variant has one. This template takes no messages. A Spanish speaker hears
    it in Spanish first."""
    phone = variant_attr(conv, "phone_number")
    lead = NO_NUMBER_SPANISH if reason == "SPANISH_LANGUAGE" else transfer_lead(line)
    if not lead and not phone:
        return NO_NUMBER
    first = f'Say first: "{lead}" Then say' if lead else "Say"
    give = (
        f", then give them our phone number, {phone}, to reach the team"
        if phone
        else ""
    )
    return (
        "No transfer happened: there is no one to connect the caller to on this call. "
        f"{first} you can't connect them on this call{give}, and keep helping with anything else."
    )


def _ooh_utterance(conv: Conversation) -> str:
    """The closed-office line: when the office is next open, not the whole week, then the
    anything-else question. The call carries on."""
    opening = next_opening(conv)
    again = (
        f" We're open again {opening}, so please give us a call then."
        if opening
        else ""
    )
    return (
        f"I'm sorry, our office is closed right now.{again} Is there anything else I can help "
        "with in the meantime?"
    )


def routed_destination(conv, requested: str) -> str:
    """The queue that takes the call: the one asked for when it is one of the project's handoffs
    with a number, otherwise customer care. Blank and deleted queues are treated the same."""
    if requested == DEFAULT_DESTINATION or not _known_destination(conv, requested):
        return DEFAULT_DESTINATION
    return DEFAULT_DESTINATION if _no_number(conv, requested) else requested


def emergency_destination(conv) -> str:
    """The emergency team takes the transfer at any hour. Until `EMERGENCY` in
    config/handoffs.yaml has a number, it goes to customer care."""
    return routed_destination(conv, EMERGENCY)


def _known_destination(conv, destination: str) -> bool:
    """True when the queue is one of the project's handoffs, or the handoff config isn't known."""
    handoffs = getattr(conv, "handoffs", None)
    return not isinstance(handoffs, dict) or destination in handoffs


def _no_number(conv, destination: str) -> bool:
    """True when the handoff config is known and has no number for this queue."""
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return False
    sip = getattr(handoffs.get(destination), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return not number or number.upper() in {"N/A", "NA", "-"}


def required_handoff(
    conv: Conversation,
    handoff_reason: str,
    handoff_utterance: str,
    handoff_destination: str,
):
    """Transfer to a queue. Task tools call this directly when a task has to go to the team."""
    reason = (handoff_reason or "").strip().upper() or "UNSPECIFIED"
    requested = (handoff_destination or "").strip().upper() or DEFAULT_DESTINATION
    # From the request, not the routed queue: an emergency still skips the out-of-hours line
    # when EMERGENCY has been deleted, renamed or left blank.
    emergency = requested == EMERGENCY
    destination = routed_destination(conv, requested)
    if not _known_destination(conv, requested):
        conv.log.warning(
            "Unknown handoff destination, using default",
            handoff_destination=requested,
            handoff_to=destination,
        )
    elif destination != requested:
        conv.log.info(
            "Handoff destination has no number, using default",
            handoff_destination=requested,
        )
    utterance = handoff_utterance or DEFAULT_HANDOFF_UTTERANCE

    conv.state.handoff_reason = reason
    conv.state.handoff_destination = destination
    conv.write_metric("HANDOFF_REASON", reason)
    conv.write_metric("HANDOFF_TO", destination)

    if (
        conv.state.is_ooh and not emergency
    ):  # the emergency team takes calls at any hour
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        return {
            "utterance": _ooh_utterance(conv),
            "end_turn": True,
            "content": "No transfer happened: the office is closed. Keep helping with anything "
            "else; don't say you're putting them through.",
        }

    if _no_number(conv, destination):
        conv.log.warning(
            "No transfer number configured", handoff_to=destination, reason=reason
        )
        return no_number_reply(conv, reason, utterance)

    if conv.env in ("sandbox", "draft"):
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=destination)
        return {"utterance": utterance, "hangup": True}

    return conv.call_handoff(
        destination=destination, reason=reason, utterance=utterance
    )


@func_description(
    "Transfer the caller to a person. When to call it is set out in the human help rules."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise the reason code your instructions give, e.g. "COMPLAINT".',
)
def handoff(conv: Conversation, reason: str):
    key = str(reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    return required_handoff(
        conv,
        key,
        REASON_UTTERANCES.get(key, DEFAULT_HANDOFF_UTTERANCE),
        REASON_DESTINATIONS.get(key, DEFAULT_DESTINATION),
    )
