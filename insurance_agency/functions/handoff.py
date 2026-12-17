from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to CLIENT_SERVICE, LICENSED_AGENTS and CLAIMS, which reasons don't
# do in V1: platform reasons send every handoff to the default destination until per-department
# reasons are added. Its opening-hours and transfer checks only apply when it is used. To restore
# the routing, reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding
# lines) and set the reasons it replaces to not offered on calls, so the agent doesn't get two
# ways to transfer.
"""One transfer tool. When to call it is prompting (rules.txt ## Human help); this just transfers.

Task tools that must hand the call over (a quote ready for a licensed agent, a task switched off)
call required_handoff with their own reason, line and team.

Out of hours (the `opening_hours` attribute, computed at call start) nobody is put through: the
caller hears that the office is closed and when it opens, and the call goes on, so a claim or a
message (while the take_message flow is on) can still be taken. Blank hours are never closed.
Safety never needs a transfer: the safety_first tool tells the caller to call the emergency
number.
"""

from functions import connector_flows, dates, hours

DEFAULT_DESTINATION = "CLIENT_SERVICE"
DESTINATIONS = ("CLIENT_SERVICE", "LICENSED_AGENTS", "CLAIMS")

DEFAULT_HANDOFF_UTTERANCE = (
    "Of course. I'll put you through to our team now. One moment, please."
)

# Reasons that go to a team other than client service. Anything else goes to client service.
REASON_DESTINATIONS = {
    "NEW_BUSINESS": "LICENSED_AGENTS",
    "QUOTE": "LICENSED_AGENTS",
    "QUALIFIED_LEAD": "LICENSED_AGENTS",
    "QUOTE_FOLLOW_UP": "LICENSED_AGENTS",
    "CLAIM_STATUS": "CLAIMS",
    "CLAIMS": "CLAIMS",
    "REPORT_CLAIM_UNAVAILABLE": "CLAIMS",
}

# Lines other than the default, said as the transfer starts.
REASON_UTTERANCES = {
    "NEW_BUSINESS": "Of course. I'll put you through to one of our licensed agents now. One "
    "moment, please.",
    "QUOTE": "Of course. I'll put you through to one of our licensed agents now. One moment, "
    "please.",
    "QUOTE_FOLLOW_UP": "Of course. I'll put you through to one of our licensed agents now. One "
    "moment, please.",
    "CLAIM_STATUS": "Of course. I'll put you through to our claims team now. One moment, please.",
    "CLAIMS": "Of course. I'll put you through to our claims team now. One moment, please.",
    "COMPLAINT": "I'm really sorry to hear that. I'll put you through to our team so they can "
    "help. One moment, please.",
}

NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, offer to take a message for the team (start_message), and keep "
    "helping with anything else."
)
NO_NUMBER_NO_MESSAGE = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, and keep helping with anything else."
)


def _closed(conv, reason: str) -> str:
    """Out of hours: no transfer, and the call goes on."""
    opens = hours.opens_again(conv, dates.now(conv))
    back = f" We're open again {opens}." if opens else ""
    conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
    if not connector_flows.flow_enabled(conv, "take_message"):
        return (
            "NOT TRANSFERRED: the office is closed. Say: \"I'm sorry, our office is closed right "
            f"now, so I can't put you through.{back}\" Never promise a callback. "
            'Then ask: "Is there anything else I can help with in the meantime?"'
        )
    return (
        "NOT TRANSFERRED: the office is closed. Say: \"I'm sorry, our office is closed right now, "
        f"so I can't put you through.{back} I can take a message for the team if you'd like.\" "
        "If they want a message, call start_message. "
        'Then ask: "Is there anything else I can help with in the meantime?"'
    )


def _no_number(conv, destination: str) -> bool:
    """True when the handoff config is known and has no number for this team."""
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return False
    sip = getattr(handoffs.get(destination), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return not number or number.upper() in {"N/A", "NA", "-"}


def required_handoff(
    conv: Conversation, reason: str, utterance: str, destination: str = ""
):
    """Transfer to a team. Task tools call this directly when a task has to go to the team."""
    reason = (reason or "").strip().upper() or "UNSPECIFIED"
    destination = (destination or "").strip().upper() or REASON_DESTINATIONS.get(
        reason, DEFAULT_DESTINATION
    )
    if destination not in DESTINATIONS:
        conv.log.warning(
            "Unknown handoff destination, using default", handoff_to=destination
        )
        destination = DEFAULT_DESTINATION
    utterance = utterance or DEFAULT_HANDOFF_UTTERANCE

    conv.state.handoff_reason = reason
    conv.state.handoff_destination = destination
    conv.write_metric("HANDOFF_REASON", reason)

    if conv.state.is_ooh:
        return _closed(conv, reason)
    if _no_number(conv, destination):
        conv.log.warning(
            "No transfer number configured", handoff_to=destination, reason=reason
        )
        return (
            NO_NUMBER
            if connector_flows.flow_enabled(conv, "take_message")
            else NO_NUMBER_NO_MESSAGE
        )
    conv.write_metric("HANDOFF_TO", destination)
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
    'Use "speak_to_human" when the caller asked for a person; otherwise the reason code your instructions give, e.g. "CLAIM_STATUS", "BILLING", "COMPLAINT".',
)
def handoff(conv: Conversation, reason: str):
    key = str(reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    return required_handoff(
        conv,
        key,
        REASON_UTTERANCES.get(key, DEFAULT_HANDOFF_UTTERANCE),
        REASON_DESTINATIONS.get(key, DEFAULT_DESTINATION),
    )
