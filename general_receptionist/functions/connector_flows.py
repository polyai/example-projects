"""Flows that need the business's own system, and the switch that turns each one off.

Both flows deliver through functions/connectors_message.py: attach Slack, set the variant's
message_channel, publish, and messages and urgent flags are posted there. Until then the platform
switches both flows off, and in pre-release and live the code does too (DELIVERY_FLOWS), so a
caller is never told a message was passed on when nothing can deliver it. Branch, draft and
sandbox keep messages on the call, so test calls work with nothing connected.

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow (with message_channel set).
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away (or, with no handoff number, tells them how to reach us), and
nothing in the flow runs. Danger at the premises still gets the safety line first. The flow
stays in the project: setting the switch back to true (or removing it) brings it back.
Turn a switch on for a live project only once the flow is wired to a real system and tested:
attaching a connector does not wire it.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message

CONNECTOR_FLOWS_JSON = """
{
  "take_message": {
    "ready_with": [
      "slack"
    ],
    "suggest": [
      "slack",
      "zapierApp"
    ],
    "custom_integration": "Your inbox, CRM or team chat (e.g. Gmail, HubSpot, Slack): save the caller's message with who it's for, their name and their number.",
    "switch": "take_message_flow_enabled"
  },
  "urgent": {
    "ready_with": [
      "slack"
    ],
    "suggest": [
      "slack",
      "zapierApp"
    ],
    "custom_integration": "Your alerts (e.g. a text to the owner's phone, Slack, PagerDuty): send an urgent flag with the caller's name, number and what's wrong, and add any message they leave to it.",
    "switch": "urgent_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the handoff reason, and what the agent can't do, for the line
# said as the transfer starts or as the caller is told how to reach us.
SWITCHED_OFF = {
    "take_message": ("TAKE_MESSAGE", "I can't take messages on this line"),
    "urgent": ("URGENT_FLAG", "I can't flag urgent problems on this line"),
}

OFF_VALUES = (False, "false", "False", "off", "0", 0)

# Flows that run in pre-release and live only while a message can be delivered: a ready_with
# connector attached and message_channel set (connectors_message.resolve).
DELIVERY_FLOWS = ("take_message", "urgent")
LIVE_ENVS = connectors_message.LIVE_ENVS


@func_description("[UTIL] Connector flow tags and switches, not callable directly")
def connector_flows(conv: Conversation):
    return "Connector flow tags and switches."


def flow_enabled(conv, flow: str) -> bool:
    """False when real-time config switches this tagged flow off, or, in pre-release and live,
    when a delivery flow has nothing to deliver through."""
    tag = CONNECTOR_FLOWS.get(flow)
    if not tag:
        return True
    live = (getattr(conv, "env", "") or "").lower() in LIVE_ENVS
    if flow in DELIVERY_FLOWS and live and connectors_message.resolve(conv) is None:
        return False
    config = conv.real_time_config if isinstance(conv.real_time_config, dict) else {}
    settings = config.get("settings") or {}
    return settings.get(tag["switch"], True) not in OFF_VALUES


def switched_off(conv, flow: str):
    """None while the flow is on; otherwise the transfer to the team, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, what = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, what)


def gate(conv, flow: str):
    """The task gate: the transfer when the task is switched off, else None. This template has
    no ID&V: nothing it does reads or changes an existing record."""
    return switched_off(conv, flow)
