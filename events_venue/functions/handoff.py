from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""Transfers to the events team.

One model-callable tool, `handoff`, with a reason; `agent_settings/rules.txt` `## Human help`
says when to use it. Task tools call `required_handoff` for their own transfers (a number they
couldn't take, a system error, a switched-off flow).

Out of hours (from the `opening_hours` attribute, functions/hours.py) a transfer doesn't go
through: the caller is told when the events office opens and offered a message. An emergency
and a system error go through at any hour. A reason whose destination has no number configured
says so and the agent keeps helping.
"""

from functions import connector_flows, dates, hours

DESTINATION = "EVENTS_TEAM"  # config/handoffs.yaml
MOCK_ENVS_EXCLUDED = ("pre-release", "pre_release", "live")
# Transfers that go through out of hours too: a tool that can't finish and must hand over.
ALWAYS_TRANSFER = ("API_ERROR", "EMERGENCY")
DEFAULT_UTTERANCE = (
    "Of course, I'll put you through to the events team. One moment, please."
)


def open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def _configured(conv, destination: str) -> bool:
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return True
    sip = getattr(handoffs.get(destination), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return bool(number) and number.upper() not in {"N/A", "NA", "-"}


def closed_reply(conv) -> str:
    """What to say instead of a transfer when the events office is closed."""
    if conv.current_flow:
        conv.exit_flow()
    hours_line = hours.say_open_now(conv, dates.now(conv))
    if not connector_flows.flow_enabled(conv, "take_message"):
        return (
            "NOT TRANSFERRED: the events office is closed right now, so you can't put the caller "
            f"through. Tell them that{': ' + hours_line if hours_line else '.'} Ask them to call "
            "back when it's open. During an event, an urgent problem goes to "
            "alert_event_manager. Never promise a callback. "
            'Then ask: "Is there anything else I can help with in the meantime?"'
        )
    return (
        "NOT TRANSFERRED: the events office is closed right now, so you can't put the caller "
        f"through. Tell them that{': ' + hours_line if hours_line else '.'} Offer to take a "
        "message for the events team (call start_message if they want one, unless you're taking "
        "one now). During an event, an urgent problem goes to alert_event_manager. Never promise "
        "a callback. "
        'Then ask: "Is there anything else I can help with in the meantime?"'
    )


def no_number_reply(conv) -> str:
    """What to say when there's no number to put the caller through to."""
    if not connector_flows.flow_enabled(conv, "take_message"):
        return (
            "No transfer happened: there's no one to connect the caller to on this call. Say "
            "so in one short sentence, then keep helping with anything else."
        )
    return (
        "No transfer happened: there's no one to connect the caller to on this call. Say "
        "so in one short sentence, then keep helping: offer to take a message for the "
        "events team (start_message)."
    )


def _route(conv, reason: str, utterance: str):
    reason = (reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if reason not in ALWAYS_TRANSFER and not open_now(conv):
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        return closed_reply(conv)
    if not _configured(conv, DESTINATION):
        conv.write_metric("HANDOFF_NOT_CONFIGURED", reason)
        return {"content": no_number_reply(conv)}
    utterance = (utterance or "").strip() or DEFAULT_UTTERANCE
    conv.write_metric("HANDOFF_TO", DESTINATION)
    if (conv.env or "").lower() not in MOCK_ENVS_EXCLUDED:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=DESTINATION)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=DESTINATION, reason=reason, utterance=utterance
    )


def required_handoff(conv, reason: str, utterance: str):
    """A task tool's own transfer: it can't finish, or its flow is switched off."""
    return _route(conv, reason, utterance)


@func_description(
    "Put the caller through to the events team. Call it in the same turn you say you're putting them through, with the reason; the tool says the line. It checks the events office is open."
)
@func_parameter(
    "reason",
    "speak_to_human (they asked for a person), or a short reason in your words.",
)
@func_parameter(
    "utterance", "What to say as the transfer starts. Empty for the tool's own line."
)
def handoff(conv: Conversation, reason: str, utterance: str):
    return _route(conv, reason, utterance)
