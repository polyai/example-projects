"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the company's moving software (surveys and estimates) or its office inbox (messages).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's start tool puts the
caller through to the office straight away, and nothing in the flow runs. The flow stays in
the project: setting the switch back to true (or removing it) brings it back. Turn a switch on
for a live project only once the flow is wired to a real system and tested: attaching a
connector does not wire it.

The urgent report is not tagged: its safety step is said whatever is connected.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message

CONNECTOR_FLOWS_JSON = """
{
  "quote_and_survey": {
    "ready_with": [],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your moving software (e.g. SmartMoving, Supermove): find open estimator survey slots, book an in-home or video survey, and save the lead with the move details and the phone range given.",
    "switch": "quote_and_survey_flow_enabled"
  },
  "take_message": {
    "ready_with": [
      "slack"
    ],
    "suggest": [
      "slack",
      "zapierApp"
    ],
    "custom_integration": "Your moving software or office inbox (e.g. SmartMoving, Supermove, a shared email inbox): save a message with the caller's name, number and what it's about.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "quote_and_survey": (
        "QUOTE_UNAVAILABLE",
        "For a price or a survey I'll need to put you through to the office. One moment, please.",
    ),
    "take_message": (
        "MESSAGE_UNAVAILABLE",
        "I'll put you through to the office so they can help. One moment, please.",
    ),
}

OFF_VALUES = (False, "false", "False", "off", "0", 0)

# Flows that run in pre-release and live only while a message can be delivered: a ready_with
# connector attached and message_channel set (connectors_message.resolve). Otherwise the
# caller would hear the message was taken while it stays on the call.
DELIVERY_FLOWS = ("take_message",)


@func_description("[UTIL] Connector flow tags and switches, not callable directly")
def connector_flows(conv: Conversation):
    return "Connector flow tags and switches."


def flow_enabled(conv, flow: str) -> bool:
    """False when real-time config switches this tagged flow off, or, in pre-release and live,
    when a delivery flow has nothing to deliver through."""
    tag = CONNECTOR_FLOWS.get(flow)
    if not tag:
        return True
    live = (getattr(conv, "env", "") or "").lower() in connectors_message.LIVE_ENVS
    if flow in DELIVERY_FLOWS and live and connectors_message.resolve(conv) is None:
        return False
    config = conv.real_time_config if isinstance(conv.real_time_config, dict) else {}
    settings = config.get("settings") or {}
    return settings.get(tag["switch"], True) not in OFF_VALUES


def gate(conv, flow: str):
    """None while the flow is on; otherwise the transfer to the office, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, line)
