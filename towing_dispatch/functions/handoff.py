from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code (job
# tools reach the on-call dispatcher through to_dispatcher). Its opening-hours and transfer checks
# only apply when it is used. To switch to code handoffs, reference {{fn:handoff}} in rules.txt
# (the person-request and misunderstanding lines) and set the reasons it replaces to not offered
# on calls, so the agent doesn't get two ways to transfer.
"""Transfers to the office and the on-call dispatcher.

- `handoff(reason)`, the one model-callable transfer tool, puts the caller through to the
  office. When to call it is set out in agent_settings/rules.txt `## Human help`.
- To the office (`transfer`, also `required_handoff`): when the message tool can't finish (a
  number it couldn't take after the last attempt, a system error) or a flow is switched off in
  real-time config (functions/connector_flows.py). Out of office hours (from the `opening_hours` attribute,
  functions/hours.py) the transfer doesn't go through and the caller hears when the office
  opens, unless the reason is in ALWAYS_TRANSFER.
- To the on-call dispatcher: when a roadside job can't be logged (a number the job tools
  couldn't take, a system error) or dispatch is switched off. A stranded caller is never held
  to office hours.

A destination with no number configured gets a plain "can't connect you on this call" and the
agent keeps helping. A message is offered only while the take_message flow is on.
"""

from functions import connector_flows, dates, hours

OFFICE = "office"  # config/handoffs.yaml
DISPATCHER = "dispatcher"  # config/handoffs.yaml
MOCK_ENVS_EXCLUDED = ("pre-release", "pre_release", "live")
# Office transfers that go through out of hours too: a tool that can't finish and must hand over.
ALWAYS_TRANSFER = ("API_ERROR",)
DEFAULT_LINE = "Of course. I'll put you through to the office now. One moment, please."
NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Tell them "
    "you can't connect them on this call, offer to take a message (start_message), and keep "
    "helping."
)
NO_NUMBER_NO_MESSAGE = (
    "No transfer happened: there is no one to connect the caller to on this call. Tell them "
    "you can't connect them on this call, and keep helping."
)


def open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def _number_configured(conv, destination: str) -> bool:
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return True  # Nothing to check against: let the platform decide.
    target = handoffs.get(destination)
    if target is None:
        return False
    config = getattr(target, "sip_config", None) or {}
    number = str(
        config.get("phone_number", "") if isinstance(config, dict) else ""
    ).strip()
    return bool(number) and number.upper() != "N/A"


def _put_through(conv, destination: str, reason: str, utterance: str):
    utterance = (utterance or "").strip() or DEFAULT_LINE
    if not _number_configured(conv, destination):
        conv.log.warning("No transfer number configured", handoff_reason=reason)
        return (
            NO_NUMBER
            if connector_flows.flow_enabled(conv, "take_message")
            else NO_NUMBER_NO_MESSAGE
        )
    conv.write_metric("HANDOFF_TO", destination)
    if (conv.env or "").lower() not in MOCK_ENVS_EXCLUDED:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=destination)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=destination, reason=reason, utterance=utterance
    )


def transfer(conv, reason: str, utterance: str):
    """Put the caller through to the office, or say why not when it's closed."""
    reason = (reason or "").strip().upper() or "UNSPECIFIED"
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if not open_now(conv) and reason not in ALWAYS_TRANSFER:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        if conv.current_flow:
            conv.exit_flow()
        said = hours.say_open_now(conv, dates.now(conv))
        phone = dates.attr(conv, "phone_number")
        back = f" on {phone}" if phone else ""
        offer = (
            ", or offer to take a message (start_message)"
            if connector_flows.flow_enabled(conv, "take_message")
            else ""
        )
        return (
            "The office is closed right now, so you can't put the caller through. Say you're "
            f"sorry you couldn't finish this{': ' + said if said else '.'} Suggest they call "
            f"back{back} when the office is open{offer}. Never promise a callback. "
            'Then ask: "Is there anything else I can help with in the meantime?"'
        )
    return _put_through(conv, OFFICE, reason, utterance)


def to_dispatcher(conv, reason: str, utterance: str):
    """Put a roadside job through to the on-call dispatcher, at any hour."""
    reason = (reason or "").strip().upper() or "UNSPECIFIED"
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    return _put_through(conv, DISPATCHER, reason, utterance)


required_handoff = transfer


@func_description(
    "Put the caller through to the office. When to call it is set out in the human help rules."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise a short reason code in capitals, e.g. "BILLING", "IMPOUND", "COMPLAINT".',
)
def handoff(conv: Conversation, reason: str):
    reason = (reason or "").strip() or "speak_to_human"
    return transfer(conv, reason, DEFAULT_LINE)
