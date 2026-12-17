# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to DEFAULT, CARD_SECURITY and DISPUTES, which reasons don't do in
# V1: platform reasons send every handoff to the default destination until per-department reasons
# are added. Its opening-hours and transfer checks only apply when it is used. To restore the
# routing, reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines)
# and set the reasons it replaces to not offered on calls, so the agent doesn't get two ways to
# transfer.
import re

from _gen import *  # <AUTO GENERATED>
from functions import hours, policy

IDNV_REASONS = (
    "IDNV_FAILED",
    "IDNV_ACCOUNT_NOT_FOUND",
    "IDNV_PHONE_NOT_CAPTURED",
    "IDNV_DECLINED",
)

REASON_TO_TARGET = {
    "CARD_LOST_STOLEN": "CARD_SECURITY",
    "CARD_FRAUD": "CARD_SECURITY",
    "SCAM_REPORTED": "CARD_SECURITY",
    "ACCOUNT_LOCKED": "CARD_SECURITY",
    "TRANSACTION_DISPUTE": "DISPUTES",
    **dict.fromkeys(IDNV_REASONS, "CARD_SECURITY"),
}

# Every ID&V failure gets the same line: it never says which detail failed or whether an
# account exists on the number.
IDNV_UTTERANCE = (
    "I'm sorry, I haven't been able to confirm your details, so I'll put you through to our card "
    "security team, who can help. One moment, please."
)
TEAM_UTTERANCE = "No problem. I'll put you through to the team now. One moment, please."

HANDOFF_UTTERANCES = {
    "CARD_LOST_STOLEN": "Of course. I'll put you through to our card security team now. One "
    "moment, please.",
    "CARD_FRAUD": "Of course. I'll put you through to our fraud team now. One moment, please.",
    # A scam text or call where nothing was shared: the safety line is spoken with the transfer.
    "SCAM_REPORTED": "Thanks for letting us know. Please don't reply or click any links. I'll put "
    "you through to our fraud team so they can look into it. One moment, please.",
    "TRANSACTION_DISPUTE": "Of course. I'll put you through to our disputes team now. One moment, "
    "please.",
    "COMPLAINT": "I'm really sorry to hear that. I'll put you through to someone who can help. One "
    "moment, please.",
    "FINANCIAL_HARDSHIP": "I'm sorry you're going through that. Our team can talk through the "
    "options with you, so I'll put you through now. One moment, please.",
    "API_ERROR": "I'm sorry, I'm having trouble with our system right now, so I'll put you through "
    "to the team. One moment, please.",
    "THREAT_TO_LIFE": "I'll put you through to someone right now. One moment, please.",
    **dict.fromkeys(IDNV_REASONS, IDNV_UTTERANCE),
}

# Card security reasons go through at any hour while policy_fraud_line_hours says 24/7 (the
# default); with other hours they follow the opening hours. A threat to life always goes through.
CARD_SECURITY_REASONS = {
    r for r, target in REASON_TO_TARGET.items() if target == "CARD_SECURITY"
}
ALWAYS_OPEN = CARD_SECURITY_REASONS | {"THREAT_TO_LIFE"}


def always_open(conv) -> set:
    if policy.fraud_line_always_open(conv):
        return ALWAYS_OPEN
    return {"THREAT_TO_LIFE"}


def closed_line(conv) -> str:
    """Out of hours: when the team is back, and an offer of more help. The call stays up."""
    back = hours.next_opening(conv)
    when = f" They're back at {back}." if back else ""
    return (
        f"Our team's closed right now, I'm afraid.{when} Is there anything I can help with in "
        "the meantime?"
    )


def transfer_closed(conv, reason: str) -> bool:
    """True when the variant's hours say closed. A threat to life is always transferred, and
    card security reasons while the fraud line is 24/7; blank hours count as open."""
    if reason in always_open(conv):
        return False
    return hours.is_open(conv) is False


NO_CONNECTION = (
    "No transfer happened: there is no one to connect the caller to on this call. Say so and "
    "keep helping with anything else."
)
# What a reason's transfer line told the caller that must still be said, first, with no transfer
# (no one to connect to, or the team closed).
NO_CONNECTION_FIRST = {
    "THREAT_TO_LIFE": "If you're in danger right now, please hang up and call 911.",
    "SCAM_REPORTED": "Thanks for letting us know. Please don't reply or click any links.",
}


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


def _variant(conv, name: str) -> str:
    value = getattr(conv.variant, name, "") if conv.variant else ""
    return value.strip() if isinstance(value, str) else ""


def no_connection(conv, reason: str, destination: str, line: str = "") -> str:
    """No transfer: the reason's safety line first (otherwise what the line said before the
    transfer), then "can't connect", then the number the caller can ring (the fraud line for
    card security, else customer service) when the variant has one. This template takes no
    messages."""
    first = policy.local_emergency(
        conv, NO_CONNECTION_FIRST.get(reason) or transfer_lead(line)
    )
    if destination == "CARD_SECURITY" and _variant(conv, "fraud_phone_number"):
        number, label = (
            _variant(conv, "fraud_phone_number"),
            "lost, stolen and fraud line",
        )
    else:
        number, label = _variant(conv, "phone_number"), "customer service number"
    if not first and not number:
        return NO_CONNECTION
    said = f'Say first: "{first}" Then say' if first else "Say"
    give = (
        f", then give them our {label}, {number}, to reach the team" if number else ""
    )
    return (
        "No transfer happened: there is no one to connect the caller to on this call. "
        f"{said} you can't connect them on this call{give}, and keep helping with anything else."
    )


def _no_number(conv, destination: str) -> bool:
    """True when the handoff config is known and has no number for this destination."""
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return False
    sip = getattr(handoffs.get(destination), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return not number or number.upper() in {"N/A", "NA", "-"}


def transfer(conv, reason: str, utterance: str = ""):
    """Put the caller through. Task tools call this directly for the transfers a task needs
    (identity not confirmed, card security, API down); the model calls it through `handoff`.
    `utterance` replaces the reason's line, for a tool that speaks its own done line with it."""
    reason = (reason or "").strip().upper().replace(" ", "_") or "SPEAK_TO_HUMAN"
    utterance = utterance or HANDOFF_UTTERANCES.get(reason, TEAM_UTTERANCE)
    destination = REASON_TO_TARGET.get(reason, "DEFAULT")

    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    conv.write_metric("HANDOFF_TO", destination)

    if transfer_closed(conv, reason):
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        conv.state.handoff_reason = ""
        first = policy.local_emergency(conv, NO_CONNECTION_FIRST.get(reason, ""))
        return {
            "utterance": " ".join(filter(None, (first, closed_line(conv)))),
            "end_turn": True,
            "content": "No transfer happened: the team is closed. Keep helping with anything else.",
        }

    if _no_number(conv, destination):
        conv.log.warning(
            "No transfer number configured", reason=reason, handoff_to=destination
        )
        conv.state.handoff_reason = ""
        return {"content": no_connection(conv, reason, destination, utterance)}

    if conv.env in ("sandbox", "draft"):
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=destination)
        return {"utterance": utterance, "hangup": True}

    try:
        return conv.call_handoff(
            destination=destination, reason=reason, utterance=utterance
        )
    except Exception as error:
        conv.log.warning(
            "No transfer destination configured",
            reason=reason,
            error_type=type(error).__name__,
        )
        conv.state.handoff_reason = ""
        return {"content": no_connection(conv, reason, destination, utterance)}


@func_description(
    "Transfer the caller to the card services team. When to call it is set out in the human help rules."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person. Otherwise one of: CARD_LOST_STOLEN (card security), CARD_FRAUD, SCAM_REPORTED (a scam text or call, nothing shared), TRANSACTION_DISPUTE, COMPLAINT, FINANCIAL_HARDSHIP, THREAT_TO_LIFE, NON_ENGLISH_REQUESTED, REPLACEMENT_CARD, CARD_DECLINED, OUT_OF_SCOPE, or a short snake_case reason for what they need.',
)
def handoff(conv: Conversation, reason: str):
    return transfer(conv, reason)
