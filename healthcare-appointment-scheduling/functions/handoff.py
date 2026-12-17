# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to DEFAULT, SCHEDULING, CLINICAL_SUPPORT, BILLING, RECORDS,
# EMERGENCY, MEDICAL_EMERGENCY and MENTAL_HEALTH_EMERGENCY, which reasons don't do in V1: platform
# reasons send every handoff to the default destination until per-department reasons are added.
# Its opening-hours and transfer checks only apply when it is used. To restore the routing,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
import re

from _gen import *  # <AUTO GENERATED>
from functions import appointments, policy
from functions.start_function import _is_ooh, local_now

HANDOFF_LOG_PREFIX = "[handoff]: "

DEFAULT_HANDOFF_UTTERANCE = (
    "No problem. I'll put you through to the team now. One moment, please."
)

# The safety lines (designs/healthcare.md 2.6). Spoken verbatim by this tool, whatever the
# model passes, so they can't be reworded, delayed or said twice.
SAFETY_LINES = {
    "MEDICAL_EMERGENCY": (
        "If this is an emergency, please hang up and call 911 now. If you can't, stay on the "
        "line and I'll put you through to our clinical team."
    ),
    "MENTAL_HEALTH_EMERGENCY": (
        "I'm really sorry you're feeling like this. You're not alone, and there are people who "
        "can help right now. If you're in immediate danger, please call 911, and you can call or "
        "text 988 at any time. I'm going to put you through to someone now, so please stay on "
        "the line."
    ),
    "EMERGENCY": (
        "If you're in danger, please hang up and call 911 now. If you can't, stay on the line "
        "and I'll put you through to our team."
    ),
}

# Where a safety line starts promising a transfer; with no number, what comes before is said.
NO_TRANSFER_CUT = r"\s+(?:If you can't, stay on|I'm going to put you through)"

# Transfer lines held in code: one warm sentence and "One moment, please."
REASON_LINES = {
    **SAFETY_LINES,
    "SAME_DAY_TRIAGE": "Of course. I'll put you through to our nurse now. One moment, please.",
    "SPEAK_TO": "Of course. I'll put you through to our nurse now. One moment, please.",
    "MEDICATION_QUESTION": "Of course. I'll put you through to our nurse now. One moment, please.",
    "LAB_RESULTS": (
        "Of course. I'll put you through to our clinical team now. One moment, please."
    ),
    "NEW_PATIENT": (
        "Welcome! Our scheduling team gets new patients set up. I'll put you through now. One "
        "moment, please."
    ),
    "COMPLAINT": (
        "I'm really sorry to hear that. I'll put you through to our team so they can help. One "
        "moment, please."
    ),
    "RUNNING_LATE": (
        "Thanks for letting us know. I'll put you through to the team so they can let your "
        "provider know. One moment, please."
    ),
    "SPEAK_TO_PROVIDER": (
        "Of course. I'll put you through to our team, who can get you to the right person. One "
        "moment, please."
    ),
    "SCHEDULING": (
        "Of course. I'll put you through to our scheduling team now. One moment, please."
    ),
    "BILLING": "Of course. I'll put you through to our billing team now. One moment, please.",
    "BILL_PAYMENT": "Of course. I'll put you through to our billing team now. One moment, please.",
    "INSURANCE_CHECK": (
        "Of course. I'll put you through to our billing team now. One moment, please."
    ),
    "SLIDING_FEE_DISCOUNT": (
        "Of course. I'll put you through to our billing team now. One moment, please."
    ),
    "RECORDS": (
        "Of course. I'll put you through to our medical records team now. One moment, please."
    ),
    "HELP_WITH_FORMS": (
        "Of course. I'll put you through to our medical records team now. One moment, please."
    ),
    "QUALITY_CARE_CLERKS": (
        "Of course. I'll put you through to our quality care team now. One moment, please."
    ),
    "PREVENTATIVE_VACCINES": (
        "Of course. I'll put you through to our immunization team now. One moment, please."
    ),
    "OUT_OF_SCOPE": "Of course. I'll put you through to the team now. One moment, please.",
    "DEFAULT": DEFAULT_HANDOFF_UTTERANCE,
}

REASON_TO_TARGET = {
    "DEFAULT": "DEFAULT",
    "SPEAK_TO_HUMAN": "DEFAULT",
    "OUT_OF_SCOPE": "DEFAULT",
    "USER_INCOMPREHENSIBLE": "DEFAULT",
    "COMPLAINT": "DEFAULT",
    "QUALITY_CARE_CLERKS": "DEFAULT",
    "LANGUAGE": "SCHEDULING",
    "SCHEDULING": "SCHEDULING",
    "SPEAK_TO_PROVIDER": "SCHEDULING",
    "RUNNING_LATE": "SCHEDULING",
    "NEW_PATIENT": "SCHEDULING",
    "PREVENTATIVE_VACCINES": "SCHEDULING",
    "APPOINTMENT_NOT_PICKED": "SCHEDULING",
    "CLINICAL_SUPPORT": "CLINICAL_SUPPORT",
    "SYMPTOMS_CHECK": "CLINICAL_SUPPORT",
    "SAME_DAY_TRIAGE": "CLINICAL_SUPPORT",
    "SPEAK_TO": "CLINICAL_SUPPORT",
    "MEDICATION_QUESTION": "CLINICAL_SUPPORT",
    "LAB_RESULTS": "CLINICAL_SUPPORT",
    "SILENCE_AFTER_SPEECH": "CLINICAL_SUPPORT",
    "BILLING": "BILLING",
    "BILL_PAYMENT": "BILLING",
    "PAYMENT_PLAN": "BILLING",
    "SLIDING_FEE_DISCOUNT": "BILLING",
    "INSURANCE_CHECK": "BILLING",
    "RECORDS": "RECORDS",
    "HELP_WITH_FORMS": "RECORDS",
    "SMS_FAILURE": "DEFAULT",
    "SMS_NUMBER_NOT_CAPTURED": "DEFAULT",
    "EMERGENCY": "EMERGENCY",
    "MEDICAL_EMERGENCY": "MEDICAL_EMERGENCY",
    "MENTAL_HEALTH_EMERGENCY": "MENTAL_HEALTH_EMERGENCY",
}

PREFIX_TO_TARGET = (
    ("IDNV_", "SCHEDULING"),
    ("BOOKING_", "SCHEDULING"),
    ("CANCEL", "SCHEDULING"),
    ("RESCHEDUL", "SCHEDULING"),
)

# Out of hours, every transfer is refused except to these: emergencies and the clinical
# line, which a caller may need whatever the time.
ALWAYS_TRANSFER_TARGETS = frozenset(
    {"EMERGENCY", "MEDICAL_EMERGENCY", "MENTAL_HEALTH_EMERGENCY", "CLINICAL_SUPPORT"}
)
# Transfers the tools make when they can't finish (ID&V failed, an EHR error, cancellations
# switched off, a text that failed). Out of hours they say when the team is back instead.
TOOL_REASON_PREFIXES = (
    "IDNV_",
    "BOOKING_",
    "CANCEL",
    "RESCHEDUL",
    "SMS_",
    "APPOINTMENT_",
)


def safety_line(conv, reason: str) -> str:
    """The safety line with the clinic's emergency and crisis numbers (policy.emergency_number;
    policy_crisis_number, blank leaves the crisis line out)."""
    emergency = policy.emergency_number(conv)
    if reason == "MENTAL_HEALTH_EMERGENCY":
        crisis = policy.crisis_number(conv)
        call = f"please call {emergency}"
        call += f", and you can call or text {crisis} at any time" if crisis else ""
        return (
            "I'm really sorry you're feeling like this. You're not alone, and there are people "
            f"who can help right now. If you're in immediate danger, {call}. I'm going to put "
            "you through to someone now, so please stay on the line."
        )
    return SAFETY_LINES[reason].replace("call 911", f"call {emergency}")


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


def no_transfer_safety_line(conv, reason: str) -> str:
    """The safety line without its promise of a transfer: what must be heard when there is no
    one to connect to."""
    return re.split(NO_TRANSFER_CUT, safety_line(conv, reason), maxsplit=1)[0].strip()


def no_number_reply(conv, reason: str, line: str = "") -> str:
    """No transfer: any safety line first (otherwise what the line said before the transfer),
    then "can't connect", then our phone number when the variant has one. This template takes
    no messages."""
    phone = appointments._attr(conv, "phone_number")
    give = (
        f", then give them our phone number, {phone}, to reach the team"
        if phone
        else ""
    )
    first = ""
    if reason in SAFETY_LINES:
        conv.state.must_hear = no_transfer_safety_line(conv, reason)
        first = f'This is an emergency. Say first: "{conv.state.must_hear}" Then tell'
    elif transfer_lead(line):
        first = f'Say first: "{transfer_lead(line)}" Then tell'
    return (
        "No transfer happened: there is no one to connect the caller to on this call. "
        f"{first or 'Tell'} them you can't connect them on this call{give}, and keep helping."
    )


def reason_line(conv, reason: str) -> str:
    """The line held in code for a reason, with the clinic's policies filled in."""
    if reason in SAFETY_LINES:
        return safety_line(conv, reason)
    if reason == "RUNNING_LATE":
        grace = policy.late_arrival_grace(conv)
        if grace:
            return (
                "Thanks for letting us know. We can hold your appointment for up to "
                f"{policy.say_duration(grace)}. I'll put you through to the team so they can let "
                "your provider know. One moment, please."
            )
    return REASON_LINES.get(reason, "")


def transfers_when_closed(reason: str) -> bool:
    return resolve_target(reason) in ALWAYS_TRANSFER_TARGETS


def resolve_target(reason: str) -> str:
    if reason in REASON_TO_TARGET:
        return REASON_TO_TARGET[reason]
    for prefix, target in PREFIX_TO_TARGET:
        if reason.startswith(prefix):
            return target
    return "DEFAULT"


def closed_utterance(conv: Conversation) -> str:
    """We're closed and when we're next open. Only used when the hours are known: blank hours
    are never closed."""
    when, opens = appointments.next_open(conv, local_now(conv)[1])
    return (
        "We're closed right now, I'm afraid, so I can't put you through. "
        f"We're open again {when} from {appointments.say_time(opens)}."
    )


def tool_closed_utterance(conv: Conversation, reason: str) -> str:
    """Out of hours, a tool that can't finish says when the team can help instead."""
    when, opens = appointments.next_open(conv, local_now(conv)[1])
    back = f"from {appointments.say_time(opens)} {when.removeprefix('on ')}"
    if reason == "IDNV_DECLINED":
        return (
            "No problem. We're closed right now, but the team can help confirm your details "
            f"{back}."
        )
    if reason.startswith("IDNV_") and reason != "IDNV_API_ERROR":
        return (
            "I'm sorry, I wasn't able to confirm your details. We're closed right now, but the "
            f"team can help {back}."
        )
    return f"I'm sorry, I couldn't do that just now. We're closed right now, but the team can help {back}."


def _not_connected(utterance: str, content: str):
    """No transfer: say the line and wait for the caller; the call goes on."""
    return {
        "utterance": f"{utterance} Is there anything else I can help with in the meantime?",
        "end_turn": True,
        "content": content + " No transfer happened. Keep helping with anything else.",
    }


def _configured(conv: Conversation, handoff_to: str) -> bool:
    handoffs = conv.handoffs
    if not isinstance(handoffs, dict):
        return True  # Nothing to check against: let the platform decide.
    sip = getattr(handoffs.get(handoff_to), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return bool(number) and number.upper() not in {"N/A", "NA", "-"}


def _route(conv: Conversation, reason: str, utterance: str):
    reason = (reason or "DEFAULT").strip().upper() or "DEFAULT"
    utterance = reason_line(conv, reason) or utterance or DEFAULT_HANDOFF_UTTERANCE

    conv.log.info(f"{HANDOFF_LOG_PREFIX}received handoff request", reason=reason)

    if not transfers_when_closed(reason) and _is_ooh(conv, local_now(conv)[1]):
        conv.log.info(
            f"{HANDOFF_LOG_PREFIX}closed, not transferring", handoff_reason=reason
        )
        conv.write_metric("HANDOFF_REFUSED_CLOSED", reason)
        if reason.startswith(TOOL_REASON_PREFIXES):
            return _not_connected(
                tool_closed_utterance(conv, reason),
                "The team is closed. Do not say the task was done or that the caller was verified.",
            )
        return _not_connected(closed_utterance(conv), "The team is closed.")

    handoff_to = resolve_target(reason)
    if not _configured(conv, handoff_to):
        conv.log.warning(
            f"{HANDOFF_LOG_PREFIX}no transfer number configured",
            handoff_reason=reason,
            handoff_to=handoff_to,
        )
        return {"content": no_number_reply(conv, reason, utterance)}

    if reason in SAFETY_LINES:
        # A line that must be heard: goodbye_and_hangup says it again if it ends the call.
        conv.state.must_hear = utterance

    conv.state.handoff_reason = reason
    conv.state.handoff_to = handoff_to
    conv.log.info(
        f"{HANDOFF_LOG_PREFIX}resolved handoff destination",
        handoff_reason=reason,
        handoff_to=handoff_to,
    )

    if conv.env in ("sandbox", "draft"):
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=handoff_to)
        conv.write_metric("HANDOFF_REASON", reason)
        conv.write_metric("HANDOFF_TO", handoff_to)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(destination=handoff_to, reason=reason, utterance=utterance)


def required_handoff(conv: Conversation, reason: str, utterance: str):
    """A transfer a task tool makes itself (ID&V failed, an EHR error, a text that failed,
    silence after speech). Same routing as the public tool."""
    return _route(conv, reason, utterance)


@func_description(
    "Put the caller through to the clinic's team. When to call it is set out in the rules: the safety lines, the human help rules and the topics."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise the reason code the rules or topic give, e.g. "SAME_DAY_TRIAGE", "BILLING", "NEW_PATIENT".',
)
@func_parameter(
    "utterance",
    "Only for a line the rules tell you to pass (a caller speaking another language); otherwise empty: the tool says its own line.",
)
def handoff(conv: Conversation, reason: str, utterance: str):
    return _route(conv, reason, utterance)
