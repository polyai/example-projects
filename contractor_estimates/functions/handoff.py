from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""One transfer tool. When to call it is prompting (rules.txt ## Human help); this just transfers.

Task tools that must hand the call over (a number they couldn't take, a system error, a
switched-off flow) call required_handoff with their own reason and line.

Out of hours (from the `opening_hours` attribute, functions/hours.py) the transfer doesn't go
through: the caller is told when the office opens and, while the take_message flow is on
(functions/connector_flows.py), offered a message instead. Blank or
unreadable hours count as open. A system error still transfers. Urgent reports never wait on a
transfer: they are flagged at once (flows/urgent_report).
"""

from functions import connector_flows, dates, hours

DESTINATION = "OFFICE"  # config/handoffs.yaml, the default
MOCK_ENVS_EXCLUDED = ("pre-release", "pre_release", "live")
# Transfers that go through out of hours too: a tool that can't finish and must hand over.
ALWAYS_TRANSFER = ("API_ERROR",)

DEFAULT_HANDOFF_UTTERANCE = "Let me put you through to the office. One moment, please."
REASON_UTTERANCES = {
    "CALL_BACK": "Thanks for calling us back. Let me put you through. One moment, please.",
}
NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, offer to take a message for the office instead (start_message), "
    "and keep helping with anything else."
)
NO_NUMBER_NO_MESSAGE = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, and keep helping with anything else."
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
    return required_handoff(
        conv, key, REASON_UTTERANCES.get(key, DEFAULT_HANDOFF_UTTERANCE)
    )


def open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def _no_number(conv) -> bool:
    """True when the handoff config is known and has no number for the office."""
    queues = getattr(conv, "handoffs", None)
    if not isinstance(queues, dict):
        return False
    sip = getattr(queues.get(DESTINATION), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return not number or number.upper() in {"N/A", "NA", "-"}


def required_handoff(conv, reason: str, utterance: str = ""):
    """Put the caller through to the office, or say why not when it's closed or has no number."""
    reason = (reason or "").strip().upper() or "UNSPECIFIED"
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if not open_now(conv) and reason not in ALWAYS_TRANSFER:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        if conv.current_flow:
            conv.exit_flow()
        said = hours.say_open_now(conv, dates.now(conv))
        instead = (
            "Offer to take a message for the office instead (start_message)."
            if reason != "MESSAGE"
            and connector_flows.flow_enabled(conv, "take_message")
            else "Suggest they call back when the office is open."
        )
        return (
            "No transfer happened: the office is closed right now. Say you're sorry you can't "
            f"put them through{': ' + said if said else '.'} {instead} Never promise a callback. "
            'Then ask: "Is there anything else I can help with in the meantime?"'
        )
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
    line = utterance or DEFAULT_HANDOFF_UTTERANCE
    if (conv.env or "").lower() not in MOCK_ENVS_EXCLUDED:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=DESTINATION)
        return {"utterance": line, "hangup": True}
    return conv.call_handoff(destination=DESTINATION, reason=reason, utterance=line)


def transfer(conv, reason: str, utterance: str):
    """The task tools' transfer (kept as its own name so their calls read plainly)."""
    return required_handoff(conv, reason, utterance)
