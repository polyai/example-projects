# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to DEFAULT, PAYMENTS, CARDS, FRAUD, COMPLAINTS and
# VULNERABLE_CUSTOMER, which reasons don't do in V1: platform reasons send every handoff to the
# default destination until per-department reasons are added. Its opening-hours and transfer
# checks only apply when it is used. To restore the routing, reference {{fn:handoff}} in rules.txt
# (the person-request and misunderstanding lines) and set the reasons it replaces to not offered
# on calls, so the agent doesn't get two ways to transfer.
import re

from _gen import *  # <AUTO GENERATED>
from functions import hours, policy

# Transfer lines held in code (design 2.1-2.8 and section 3): short, warm, and they say where
# the caller is going. A reason without its own line uses its destination's.
HANDOFF_UTTERANCES = {
    # Fraud and scams (2.6)
    "FRAUD": "I'm sorry to hear that. I'll put you through to our fraud team now. One moment, please.",
    "PHISHING_ATTEMPT": (
        "Thanks for checking. We'll never ask for your PIN or password. I'll put you through to "
        "our fraud team so they can look into it. One moment, please."
    ),
    "PAYMENT_SCAM": (
        "Thanks for telling me. Before you pay anything, I'd like to put you through to our "
        "fraud team to check this is genuine. One moment, please."
    ),
    "FREEZE_LOST_STOLEN_CARD": (
        "I'll put you through to our cards team so they can block it for you now. One moment, "
        "please."
    ),
    # Vulnerable customers and hardship (2.7)
    "THREAT_TO_LIFE": (
        "I'm really sorry you're going through this. If you're in danger right now, please hang "
        "up and call 911. I'm going to put you through to a colleague who can support you. One "
        "moment, please."
    ),
    "VC_KEYWORD_TRANSFER": (
        "Of course. I'll put you through to our support team now. One moment, please."
    ),
    "PAYMENT_PLAN": "Of course. I'll put you through to them now. One moment, please.",
    "BEREAVEMENT": (
        "I'm so sorry for your loss. I'll put you through to a colleague who can help with this. "
        "One moment, please."
    ),
    "FINANCIAL_ADVICE": "Of course. I'll put you through to our team now. One moment, please.",
    # Identity (2.1)
    "THIRD_PARTY": (
        "I'm afraid I can only go through an account with the account holder, but a colleague "
        "can help if you're authorized on it. I'll put you through now. One moment, please."
    ),
    # Payments (2.3)
    "CARD_PAYMENT": "Of course. I'll put you through to our payments team now. One moment, please.",
    "PAYMENT_OVER_PHONE_LIMIT": (
        "Of course. I'll put you through to our payments team now. One moment, please."
    ),
    "CARD_DISPUTES": (
        "Of course. I'll put you through to our disputes team now. One moment, please."
    ),
    # Team requests (2.8)
    "SPEAK_TO_HUMAN": "No problem. I'll put you through to the team now. One moment, please.",
    "COMPLAINT": (
        "I'm really sorry to hear that. I'll put you through to our complaints team so they can "
        "look into it. One moment, please."
    ),
    "OUT_OF_SCOPE": (
        "That's something our team can help with. I'll put you through now. One moment, please."
    ),
    # Destination defaults
    "PAYMENTS": "Of course. I'll put you through to our payments team now. One moment, please.",
    "CARDS": "Of course. I'll put you through to our cards team now. One moment, please.",
    "COMPLAINTS": (
        "I'm really sorry to hear that. I'll put you through to our complaints team so they can "
        "look into it. One moment, please."
    ),
    "VULNERABLE_CUSTOMER": (
        "Of course. I'll put you through to our support team now. One moment, please."
    ),
    "DEFAULT": "Of course. I'll put you through to the team now. One moment, please.",
}

DEFAULT_DESTINATION = "DEFAULT"

# Every handoff reason and the queue it goes to. The model passes one of these exactly (the
# topic's reason, a rule's reason, or OUT_OF_SCOPE); the tools pass their own.
_BY_DESTINATION = {
    "FRAUD": (
        "FRAUD", "CARD_FRAUD", "PAYMENT_FRAUD", "PAYMENT_SCAM", "PHISHING_ATTEMPT",
        "INTERNET_BANK_DETAILS_COMPROMISED",
    ),
    "VULNERABLE_CUSTOMER": ("THREAT_TO_LIFE", "VC_KEYWORD_TRANSFER"),
    "COMPLAINTS": ("COMPLAINT",),
    "PAYMENTS": (
        "CARD_PAYMENT", "PAYMENT_OVER_PHONE_LIMIT", "PAYMENT_FAILED", "PAYMENT_PLAN",
        "MONEY_TRANSFER", "TRANSFER_BETWEEN_ACCOUNTS", "NEW_PAYEE", "DELETE_PAYEE",
        "RECURRING_PAYMENT", "CANCEL_AUTOPAY", "FASTER_PAYMENTS_GENERAL", "INTERNATIONAL_PAYMENTS",
        "INTERNATIONAL_PAYMENT_FEES_CARDS", "INTERNATIONAL_PAYMENT_FEES_PAYMENT",
        "PAYMENT_NOT_POSTED", "PAYMENT_NOT_RECEIVED", "PAYMENT_REVERSALS", "DUPLICATED_PAYMENT",
        "MISSED_PAYMENT", "NO_ONLINE_BANKING_FOR_PAYMENT",
    ),
    "CARDS": (
        "ACTIVATE_CARD", "UNBLOCK_CARD", "ORDER_REPLACEMENT_CARD", "FREEZE_LOST_STOLEN_CARD",
        "FORGOT_CARD_PIN", "CARD_DECLINED", "CARD_DISPUTES",
    ),
    "DEFAULT": (
        "SPEAK_TO_HUMAN", "OUT_OF_SCOPE", "THIRD_PARTY", "BEREAVEMENT", "FINANCIAL_ADVICE",
        "NON_ENGLISH_REQUESTED", "APP_GENERAL", "APP_NOT_WORKING", "BRANCH_OPENING_HOURS",
        "CHANGE_ADDRESS", "CHANGE_EMAIL", "CHANGE_STATEMENT", "CHANGE_CUSTOMER_NAME",
        "CHANGE_CUSTOMER_PHONE_NUMBER", "CHECKING_ACCOUNT_GENERAL", "CLOSE_ACCOUNT", "FEE_QUERY",
        "FORGOT_CUSTOMER_NUMBER", "GET_STATEMENT", "MISSED_CALLBACK", "ONLINE_BANKING_LOGIN",
        "ONLINE_BANKING_PROBLEMS", "OPEN_ACCOUNT", "OPEN_SAVINGS_ACCOUNT",
        "OVERDRAFT_GENERAL_ENQUIRY", "PENDING_TRANSACTIONS", "REFUND_STATUS",
        "SAVINGS_ACCOUNT_INFO", "STATEMENTS_NOT_RECEIVED", "WITHDRAWAL_LIMITS",
        # Tool-made transfers
        "API_ERROR", "IDNV_FAILED", "IDNV_ACCOUNT_NOT_FOUND", "IDNV_PHONE_NOT_CAPTURED",
        "IDNV_DECLINED", "SMS_PHONE_NUMBER_COLLECTION_FAIL",
    ),
}  # fmt: skip
REASON_DESTINATIONS = {
    reason: destination
    for destination, reasons in _BY_DESTINATION.items()
    for reason in reasons
}

# Reasons that transfer even when the team is closed (design 2.6, 2.7 and 2.8).
ALWAYS_TRANSFER = ("THREAT_TO_LIFE",)
# Out of hours these go like fraud: the 24/7 fraud line first, then the transfer. A lost or
# stolen card can't wait for the morning (Card Services does the same).
OUT_OF_HOURS_LIKE_FRAUD = ("FREEZE_LOST_STOLEN_CARD",)


def normalize_reason(reason) -> str:
    """The reason as a table key: case and surrounding spaces aside, exactly as passed."""
    return str(reason or "").strip().upper()


def resolve_destination(reason) -> str:
    """The queue for a reason in the table; the default queue for any other."""
    return REASON_DESTINATIONS.get(normalize_reason(reason), DEFAULT_DESTINATION)


def unknown_reason(reason) -> str:
    return (
        f"NOT A HANDOFF REASON: {str(reason).strip()!r}. Call handoff again with the topic's or "
        "rule's reason, or OUT_OF_SCOPE if none fits. The reasons: "
        + ", ".join(sorted(REASON_DESTINATIONS))
        + "."
    )


def closed_line(conv) -> str:
    back = hours.back_line(conv)
    return (
        "Our team's closed right now, I'm afraid. "
        + (f"{back} " if back else "")
        + "Is there anything else I can help with in the meantime?"
    )


NO_TRANSFER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, and keep helping with anything else."
)
# Danger to life: the emergency number its transfer line would have given, said first.
NO_TRANSFER_DANGER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say first: "
    "\"If you're in danger right now, please hang up and call 911.\" Then say you can't connect "
    "them on this call, and keep helping with anything else."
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


# What a transfer line told the caller that must still be said, first, with no transfer.
NO_TRANSFER_FIRST = {
    "PAYMENT_SCAM": "Thanks for telling me. Please don't pay anything until you've checked it's "
    "genuine.",
    "PHISHING_ATTEMPT": "Thanks for checking. We'll never ask for your PIN or password.",
    "THIRD_PARTY": "I'm afraid I can only go through an account with the account holder.",
}


def no_transfer(conv, code: str, destination: str, line: str = "") -> str:
    """No transfer: danger to life gives the emergency number first; a scam keeps its safety
    step first, someone else's account the account-holder rule, and any other line what it said
    before the transfer; a fraud reason gives the fraud line when the variant has one."""
    if code == "THREAT_TO_LIFE":
        return policy.local_emergency(conv, NO_TRANSFER_DANGER)
    first = NO_TRANSFER_FIRST.get(code) or transfer_lead(line)
    fraud_line = conv.state.fraud_line_spoken if destination == "FRAUD" else ""
    if not first and not fraud_line:
        return NO_TRANSFER
    said = f'Say first: "{first}" Then say' if first else "Say"
    give = f', then: "{policy.fraud_open_line(conv, fraud_line)}"' if fraud_line else ""
    return (
        "No transfer happened: there is no one to connect the caller to on this call. "
        f"{said} you can't connect them on this call{give}, and keep helping with anything else."
    )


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

    - A fraud transfer drops any payment in progress, so nothing is written after it.
    - Out of hours (hours known): the closed line instead, except fraud and a lost or stolen
      card (the 24/7 fraud line first, then the transfer) and danger to life.
    - No queue configured for the destination: no transfer, and the agent keeps helping.
    """
    code = normalize_reason(reason) or "OUT_OF_SCOPE"
    destination = resolve_destination(code)
    line = (
        utterance
        or HANDOFF_UTTERANCES.get(code)
        or HANDOFF_UTTERANCES.get(destination)
        or HANDOFF_UTTERANCES["DEFAULT"]
    )
    line = policy.local_emergency(conv, line)
    if destination == "FRAUD":
        from functions import payments

        payments.clear(conv)

    if hours.has_hours(conv) and hours.is_out_of_hours(conv):
        if destination == "FRAUD" or code in OUT_OF_HOURS_LIKE_FRAUD:
            fraud_line = conv.state.fraud_line_spoken
            if fraud_line:
                line = f"{policy.fraud_open_line(conv, fraud_line)} {line}"
        elif code not in ALWAYS_TRANSFER:
            conv.write_metric("HANDOFF_CLOSED", code)
            return {
                "utterance": closed_line(conv),
                "end_turn": True,
                "content": "No transfer happened: the team is closed right now. Keep helping.",
            }

    if not _has_number(conv, destination):
        conv.log.warning(
            "No handoff configured; not transferring", handoff_to=destination
        )
        return {"content": no_transfer(conv, code, destination, line)}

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
# The model says so with a boolean on the task tools; it's remembered for the rest of the call.
_PAYMENT_REASONS = ("SPEAK_TO_HUMAN",)


def _someone_elses_account(conv) -> bool:
    return bool(conv.state.someone_elses_account)


def someone_elses_account_transfer(conv, someone_elses_account):
    """The required THIRD_PARTY transfer for an account task on someone else's account, or None.
    A business that lets others use an account after the same identity check skips it."""
    if str(someone_elses_account).strip().lower() == "true":
        conv.state.someone_elses_account = True
    if policy.third_party_access(conv) or not _someone_elses_account(conv):
        return None
    return required_transfer(conv, "THIRD_PARTY")


def required_transfer(conv, reason, utterance=""):
    """A transfer a task, verification or safety tool makes itself, with its own line."""
    return route_transfer(conv, reason, utterance)


def transfer(conv, reason, utterance=""):
    code = normalize_reason(reason)
    paying = code in _PAYMENT_REASONS or resolve_destination(code) == "PAYMENTS"
    if paying and _someone_elses_account(conv):
        reason = "THIRD_PARTY"
    return route_transfer(conv, reason, utterance)


@func_description(
    "Transfer the caller to the team. When to call it is set out in the human help rules."
)
@func_parameter(
    "handoff_reason",
    'The reason, in capitals: "SPEAK_TO_HUMAN" when the caller asked for a person, otherwise the topic\'s or rule\'s reason, e.g. "COMPLAINT", "CARD_PAYMENT"; "OUT_OF_SCOPE" if none fits.',
)
def handoff(conv: Conversation, handoff_reason: str):
    code = normalize_reason(handoff_reason)
    if code and code not in REASON_DESTINATIONS:
        return unknown_reason(handoff_reason)
    return transfer(conv, handoff_reason)
