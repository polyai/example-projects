# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to DEFAULT, PAYMENTS, FAULTS, COMPLAINTS and PRIORITY_SERVICES,
# which reasons don't do in V1: platform reasons send every handoff to the default destination
# until per-department reasons are added. Its opening-hours and transfer checks only apply when it
# is used. To restore the routing, reference {{fn:handoff}} in rules.txt (the person-request and
# misunderstanding lines) and set the reasons it replaces to not offered on calls, so the agent
# doesn't get two ways to transfer.
import re

from _gen import *  # <AUTO GENERATED>
from functions import hours, policy

# Transfer lines held in code: short, warm, and they say where the caller is going. A reason
# without its own line uses its destination's.
HANDOFF_UTTERANCES = {
    # Scams: someone told the caller to pay (a fake disconnection threat)
    "PAYMENT_SCAM": (
        "Thanks for telling me. Before you pay anything, I'd like to put you through to a "
        "colleague to check this is genuine. One moment, please."
    ),
    # Vulnerable customers and hardship
    "THREAT_TO_LIFE": (
        "I'm really sorry you're going through this. If you're in danger right now, please hang "
        "up and call {emergency_number}. I'm going to put you through to a colleague who can support you. One "
        "moment, please."
    ),
    "MEDICAL_EQUIPMENT": (
        "Thanks for telling me. I've flagged this for priority support, and I'll put you "
        "through to our priority services team now. One moment, please."
    ),
    "VC_KEYWORD_TRANSFER": (
        "Of course. I'll put you through to our priority services team now. One moment, please."
    ),
    "PAYMENT_PLAN": "Of course. I'll put you through to them now. One moment, please.",
    "BEREAVEMENT": (
        "I'm so sorry for your loss. I'll put you through to a colleague who can help with this. "
        "One moment, please."
    ),
    # Identity
    "THIRD_PARTY": (
        "I'm afraid I can only go through an account with the account holder, but a colleague "
        "can help if you're authorized on it. I'll put you through now. One moment, please."
    ),
    # Payments
    "CARD_PAYMENT": "Of course. I'll put you through to our billing team now. One moment, please.",
    "PAYMENT_OVER_PHONE_LIMIT": (
        "Of course. I'll put you through to our billing team now. One moment, please."
    ),
    # Team requests
    "SPEAK_TO_HUMAN": "No problem. I'll put you through to the team now. One moment, please.",
    "COMPLAINT": (
        "I'm really sorry to hear that. I'll put you through to our complaints team so they can "
        "look into it. One moment, please."
    ),
    "OUT_OF_SCOPE": (
        "That's something our team can help with. I'll put you through now. One moment, please."
    ),
    # Destination defaults
    "PAYMENTS": "Of course. I'll put you through to our billing team now. One moment, please.",
    "FAULTS": "Of course. I'll put you through to our faults team now. One moment, please.",
    "COMPLAINTS": (
        "I'm really sorry to hear that. I'll put you through to our complaints team so they can "
        "look into it. One moment, please."
    ),
    "PRIORITY_SERVICES": (
        "Of course. I'll put you through to our priority services team now. One moment, please."
    ),
    "DEFAULT": "Of course. I'll put you through to the team now. One moment, please.",
}

DEFAULT_DESTINATION = "DEFAULT"

# first match wins, so priority and faults keywords stay ahead of payments
DESTINATION_RULES = [
    (
        "PRIORITY_SERVICES",
        (
            "THREAT_TO_LIFE",
            "MEDICAL_EQUIPMENT",
            "VC_KEYWORD",
            "VC",
            "VULNERABLE",
            "PRIORITY",
        ),
    ),
    ("COMPLAINTS", ("COMPLAINT",)),
    (
        "FAULTS",
        ("FAULT", "OUTAGE", "POWER_CUT", "NO_SUPPLY", "ENGINEER", "LEAK", "BROADBAND"),
    ),
    (
        "PAYMENTS",
        ("PAYMENT", "BILL", "BILLING", "BALANCE", "AUTOPAY", "DIRECT_DEBIT", "REFUND"),
    ),
]

# Reasons that transfer even when the team is closed, and that a payment caller is never
# rerouted from.
ALWAYS_TRANSFER = ("THREAT_TO_LIFE", "MEDICAL_EQUIPMENT")
# A safety line the reason's transfer line gives, said first when there's no transfer (no one
# to put the caller through to, or the team is closed).
SAFETY_FIRST = {
    "PAYMENT_SCAM": "Thanks for telling me. Please don't pay anything until you've checked it's "
    "genuine.",
}


def normalize_reason(reason) -> str:
    return re.sub(r"[^A-Z0-9_]+", "_", str(reason or "").strip().upper()).strip("_")


def resolve_destination(reason) -> str:
    code = normalize_reason(reason)
    for destination, keywords in DESTINATION_RULES:
        for keyword in keywords:
            if re.search(rf"(?:^|_){keyword}S?(?:_|$)", code):
                return destination
    return DEFAULT_DESTINATION


def closed_line(conv) -> str:
    back = hours.back_line(conv)
    return (
        "Our team's closed right now, I'm afraid. "
        + (f"{back} " if back else "")
        + "Is there anything else I can help with in the meantime?"
    )


NO_TRANSFER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, then offer to take a message for the team (call "
    "start_take_message if they want one). Never promise a callback, and keep helping with "
    "anything else."
)
NO_TRANSFER_NO_MESSAGE = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, and keep helping with anything else."
)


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


def _offers_message(conv) -> bool:
    """A message can be offered: messages aren't switched off and one isn't being taken."""
    from functions import connector_flows

    return conv.current_flow != "take_message" and connector_flows.flow_enabled(
        conv, "take_message"
    )


def no_transfer(conv, code: str, line: str = "") -> str:
    """NO_TRANSFER, plus what the transfer line would have told the caller: the emergency number
    for danger to life (said first), the priority flag for medical equipment, and otherwise what
    the line said before the transfer. The offer of a message comes last, and never for danger
    to life."""
    if code == "THREAT_TO_LIFE":
        return (
            "No transfer happened: there is no one to connect the caller to on this call. Say "
            "first: \"If you're in danger right now, please hang up and call "
            f"{policy.emergency_number(conv)}.\" Then say you can't connect them on this call, "
            "and keep helping with anything else."
        )
    offer = _offers_message(conv)
    if code in SAFETY_FIRST:
        return (
            "No transfer happened: there is no one to connect the caller to on this call. Say "
            f'first: "{SAFETY_FIRST[code]}" Then say you can\'t connect them on this call, and '
            "keep helping with anything else."
        )
    if code == "THIRD_PARTY":
        return (
            "No transfer happened: there is no one to connect the caller to on this call. Say "
            'first: "I\'m afraid I can only go through an account with the account holder." '
            "Then say you can't connect them on this call, and keep helping with anything else."
        )
    if code == "MEDICAL_EQUIPMENT":
        message = (
            ", offer to take a message for the team (call start_take_message if they want one)"
            if offer
            else ""
        )
        return (
            "No transfer happened: there is no one to connect the caller to on this call. They "
            "are flagged for priority support: tell them so, say you can't connect them on this "
            f"call{message}, and keep helping with anything else."
        )
    reply = NO_TRANSFER if offer else NO_TRANSFER_NO_MESSAGE
    lead = transfer_lead(line)
    if lead:
        reply = reply.replace(
            " Say you can't", f' Say first: "{lead}" Then say you can\'t', 1
        )
    return reply


def flag_priority(conv) -> None:
    """Medical equipment that needs power: flag the account (or the call, before ID&V) for
    priority services. Once per call."""
    if conv.state.priority_flagged:
        return
    from functions import api_client, idnv

    customer = idnv.customer(conv) or {}
    conv.state.priority_flagged = True
    conv.write_metric("PRIORITY_FLAG", "MEDICAL_EQUIPMENT")
    try:
        api_client.flag_priority(conv, customer.get("id", ""), "MEDICAL_EQUIPMENT")
    except Exception as e:  # the transfer still happens; the team records the flag
        conv.log.warning("Priority flag failed", error=str(e))


def _has_number(conv, destination: str) -> bool:
    """True when the destination is configured with a phone number to transfer to."""
    handoffs = conv.handoffs
    if handoffs is not None and not isinstance(handoffs, dict):
        return True  # Nothing to check against: let the platform decide.
    queue = (handoffs or {}).get(destination)
    if queue is None:
        return False
    sip = getattr(queue, "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return bool(number) and number.upper() not in {"N/A", "NA", "-"}


def route_transfer(conv: Conversation, reason: str, utterance: str = ""):
    """Transfer with the tool's own line (or the reason's default).

    - A scam transfer drops any payment in progress, so nothing is written after it.
    - Medical equipment that needs power flags the caller for priority services first.
    - Out of hours (hours known): the closed line instead, except danger to life and medical
      equipment. A scam's "don't pay anything" line still comes first.
    - No queue configured for the destination: no transfer, and the agent keeps helping.
    """
    code = normalize_reason(reason) or "OUT_OF_SCOPE"
    destination = resolve_destination(code)
    line = (
        utterance
        or HANDOFF_UTTERANCES.get(code)
        or HANDOFF_UTTERANCES.get(destination)
        or HANDOFF_UTTERANCES["DEFAULT"]
    ).replace("{emergency_number}", policy.emergency_number(conv))
    if code == "PAYMENT_SCAM":
        from functions import payments

        payments.clear(conv)
    if code == "MEDICAL_EQUIPMENT":
        flag_priority(conv)

    if (
        hours.has_hours(conv)
        and hours.is_out_of_hours(conv)
        and code not in ALWAYS_TRANSFER
    ):
        conv.write_metric("HANDOFF_CLOSED", code)
        say = " ".join(filter(None, (SAFETY_FIRST.get(code), closed_line(conv))))
        return (
            f'CLOSED: no transfer happened, the team is closed right now. Say: "{say}" '
            "Then wait for their answer and keep helping."
        )

    if not _has_number(conv, destination):
        conv.log.warning(
            "No handoff configured; not transferring", handoff_to=destination
        )
        return {"content": no_transfer(conv, code, line)}

    conv.state.handoff_reason = code
    conv.state.handoff_to = destination
    conv.write_metric("HANDOFF_REASON", code)
    conv.write_metric("HANDOFF_TO", destination)

    if conv.env in ("sandbox", "draft"):
        conv.log.info("Mock handoff", handoff_reason=code, handoff_to=destination)
        return {"utterance": line, "hangup": True}

    return conv.call_handoff(destination=destination, reason=code, utterance=line)


# Someone else's account (design 2.1): paying or managing a relative's or partner's account goes
# to the third-party route, whose line explains the account-holder rule, not to a payments team.
# The model says so with the account tools' someone_elses_account parameter; it is kept for the
# rest of the call.
_PAYMENT_REASONS = (
    "MONEY_TRANSFER",
    "CARD_PAYMENT",
    "BANK_TRANSFER",
    "AUTOPAY",
    "SPEAK_TO_HUMAN",
)


def someone_elses_account_transfer(conv, someone_elses_account: str):
    """The required THIRD_PARTY transfer for an account task on someone else's account, or None.
    A business that lets others use an account after the same identity check skips it."""
    if str(someone_elses_account or "").strip().lower() == "true":
        conv.state.someone_elses_account = True
    if policy.third_party_access(conv) or not conv.state.someone_elses_account:
        return None
    return required_transfer(conv, "THIRD_PARTY")


def required_transfer(conv, reason, utterance=""):
    """A transfer a task, verification or safety tool makes itself, with its own line."""
    return route_transfer(conv, reason, utterance)


def transfer(conv, reason, utterance=""):
    code = normalize_reason(reason)
    protective = code == "PAYMENT_SCAM" or code in ALWAYS_TRANSFER  # never rerouted
    paying = code in _PAYMENT_REASONS or resolve_destination(code) == "PAYMENTS"
    paying = paying and not protective
    if paying and conv.state.someone_elses_account:
        reason = "THIRD_PARTY"
    return route_transfer(conv, reason, utterance)


@func_description(
    "Transfer the caller to the team. When to call it is set out in the human help rules."
)
@func_parameter(
    "handoff_reason",
    'The reason, in capitals: "SPEAK_TO_HUMAN" when the caller asked for a person, otherwise what they need, e.g. "COMPLAINT", "FAULT_REPORT", "OUT_OF_SCOPE".',
)
def handoff(conv: Conversation, handoff_reason: str):
    return transfer(conv, handoff_reason)
