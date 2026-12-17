from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""One transfer tool. When to call it is prompting (rules.txt ## Human help); this just transfers.

Task tools that must hand the call over (a number that can't be taken, a write that fails, a
task switched off in real-time config) call required_handoff with their own reason and line.
Every transfer goes to the sales team (config/handoffs.yaml). When the dealership is closed the
caller is offered a message instead, except for a tool that can't finish.
"""

from functions import connector_flows, dates, hours

DESTINATION = "SALES_TEAM"
LIVE_ENVS = ("pre-release", "pre_release", "live")
# Transfers that go through out of hours too: a tool that can't finish and must hand over.
ALWAYS_TRANSFER = ("API_ERROR",)
DEFAULT_HANDOFF_UTTERANCE = (
    "Sure, I'll put you through to the sales team. One moment, please."
)

NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you "
    "can't connect them on this call, offer to take a message for the sales team "
    "(start_message), and keep helping."
)
NO_NUMBER_NO_MESSAGE = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, and keep helping with anything else."
)


def open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def closed_reply(conv) -> str:
    """What to say instead of a transfer when the dealership is closed."""
    hours_line = hours.say_open_now(conv, dates.now(conv))
    offer = (
        " Offer to take a message for the sales team (call start_message if they want one, "
        "unless you're taking one now)."
        if connector_flows.flow_enabled(conv, "take_message")
        else ""
    )
    return (
        "No transfer happened: the dealership is closed right now. Tell the caller "
        f"that{': ' + hours_line if hours_line else '.'}{offer} Never promise a callback."
    )


def _no_number(conv) -> bool:
    """True when the handoff config is known and has no number for the sales team."""
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return False
    sip = getattr(handoffs.get(DESTINATION), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return not number or number.upper() in {"N/A", "NA", "-"}


def required_handoff(conv: Conversation, handoff_reason: str, handoff_utterance: str):
    """Transfer to the sales team. Task tools call this directly when a task needs the team."""
    reason = (handoff_reason or "").strip().upper() or "UNSPECIFIED"
    utterance = (handoff_utterance or "").strip() or DEFAULT_HANDOFF_UTTERANCE
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if not open_now(conv) and reason not in ALWAYS_TRANSFER:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        if conv.current_flow:
            conv.exit_flow()
        return closed_reply(conv)
    if _no_number(conv):
        conv.log.warning(
            "No transfer number configured", handoff_to=DESTINATION, reason=reason
        )
        return (
            NO_NUMBER
            if connector_flows.flow_enabled(conv, "take_message")
            else NO_NUMBER_NO_MESSAGE
        )
    conv.write_metric("HANDOFF_TO", DESTINATION)
    if (conv.env or "").lower() not in LIVE_ENVS:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=DESTINATION)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=DESTINATION, reason=reason, utterance=utterance
    )


@func_description(
    "Transfer the caller to a person. When to call it is set out in the human help rules."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise a short reason code, e.g. "COMPLAINT".',
)
def handoff(conv: Conversation, reason: str):
    key = str(reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    return required_handoff(conv, key, DEFAULT_HANDOFF_UTTERANCE)
