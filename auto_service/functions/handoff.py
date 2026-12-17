from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""Transfers to the service desk.

Two ways in, one route:
- `handoff(reason)`, the one model-callable transfer tool. When to call it is set out in
  agent_settings/rules.txt `## Human help`: a caller who asks for a person, or a need the
  agent can't help with that the caller agreed to be put through for.
- `transfer(conv, reason, utterance)` (also `required_handoff`), for task tools that can't
  finish: a failed ID&V check, a number they couldn't take, a system error, a flow switched
  off in real-time config (functions/connector_flows.py).

When the variant's opening hours say the desk is closed, it offers to take a message instead
(while the take_message flow is on), except for a do-not-drive car or a system error. Unknown
hours never count as closed. A destination with no number configured gets a plain "can't connect
you on this call" and the agent keeps helping.
"""

from functions import connector_flows, dates, hours

DESTINATION = "service_desk"  # config/handoffs.yaml
MOCK_ENVS_EXCLUDED = ("pre-release", "pre_release", "live")
# Transfers that go through out of hours too: a do-not-drive car, and a tool that can't finish
# and must hand over.
ALWAYS_TRANSFER = ("API_ERROR", "EMERGENCY", "TOW_IN_UNAVAILABLE")

DEFAULT_UTTERANCE = "Sure, I'll put you through to the service desk. One moment please."
NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Tell them "
    "you can't connect them on this call, offer to take a message for the service team "
    "(start_message), and keep helping."
)
NO_NUMBER_NO_MESSAGE = (
    "No transfer happened: there is no one to connect the caller to on this call. Tell them "
    "you can't connect them on this call, and keep helping."
)


def out_of_hours(conv) -> bool:
    """Closed right now by the variant's opening hours. Unknown hours never count as closed."""
    return not hours.is_open_at(conv, dates.now(conv))


def closed_reply(conv) -> str:
    """What to say instead of a transfer when the shop is closed."""
    hours_line = hours.say_open_now(conv, dates.now(conv))
    offer = (
        " Offer to take a message for the service team (call start_message if they want one)."
        if connector_flows.flow_enabled(conv, "take_message")
        else ""
    )
    return (
        "The service desk is closed right now, so you can't put the caller through. Tell them "
        f"that{': ' + hours_line if hours_line else '.'}{offer} Never promise a callback. "
        'Then ask: "Is there anything else I can help with in the meantime?"'
    )


def _number_configured(conv) -> bool:
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return True  # Nothing to check against: let the platform decide.
    target = handoffs.get(DESTINATION)
    if target is None:
        return False
    config = getattr(target, "sip_config", None) or {}
    number = str(
        config.get("phone_number", "") if isinstance(config, dict) else ""
    ).strip()
    return bool(number) and number.upper() != "N/A"


def transfer(conv, reason: str, utterance: str):
    """Put the caller through to the service desk, or say why not."""
    reason = (reason or "").strip().upper() or "UNSPECIFIED"
    utterance = (utterance or "").strip() or DEFAULT_UTTERANCE
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)

    if out_of_hours(conv) and reason not in ALWAYS_TRANSFER:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        if conv.current_flow:
            conv.exit_flow()
        return closed_reply(conv)

    if not _number_configured(conv):
        conv.log.warning("No transfer number configured", handoff_reason=reason)
        return (
            NO_NUMBER
            if connector_flows.flow_enabled(conv, "take_message")
            else NO_NUMBER_NO_MESSAGE
        )

    conv.write_metric("HANDOFF_TO", DESTINATION)
    if (conv.env or "").lower() not in MOCK_ENVS_EXCLUDED:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=DESTINATION)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=DESTINATION, reason=reason, utterance=utterance
    )


required_handoff = transfer


@func_description(
    "Put the caller through to the service desk. When to call it is set out in the human help rules."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise a short reason code in capitals, e.g. "BILLING", "ESTIMATE", "COMPLAINT".',
)
def handoff(conv: Conversation, reason: str):
    reason = (reason or "").strip() or "speak_to_human"
    return transfer(conv, reason, DEFAULT_UTTERANCE)
