"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the company's dispatch board (roadside jobs) or its office inbox (messages).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's start tool puts the
caller through straight away (dispatch to the on-call dispatcher, at any hour; messages to the
office), and nothing in the flow runs. The flow stays in the project: setting the switch back
to true (or removing it) brings it back. Turn a switch on for a live project only once the flow
is wired to a real system and tested: attaching a connector does not wire it.

The roadside safety lines are said whatever is connected: a caller on a highway hears the
safety step before any transfer.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "dispatch": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your towing dispatch software (e.g. Towbook): create a roadside job with the service, location, vehicle, destination, agreed price and the caller's name and number, flagged urgent when the caller is on a highway or in danger.",
    "switch": "dispatch_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your towing dispatch software or office inbox (e.g. Towbook, a shared email inbox): save a message with the caller's name, number, any job number and what it's about.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "dispatch": (
        "DISPATCH_UNAVAILABLE",
        "If anyone's hurt or you're on a highway, please call {num} now and wait somewhere safe, "
        "away from traffic. I'll put you through to our dispatcher. One moment, please.",
    ),
    "take_message": (
        "MESSAGE_UNAVAILABLE",
        "I'll put you through to the office so they can help. One moment, please.",
    ),
}

OFF_VALUES = (False, "false", "False", "off", "0", 0)


@func_description("[UTIL] Connector flow tags and switches, not callable directly")
def connector_flows(conv: Conversation):
    return "Connector flow tags and switches."


def flow_enabled(conv, flow: str) -> bool:
    """False only when real-time config switches this tagged flow off."""
    tag = CONNECTOR_FLOWS.get(flow)
    if not tag:
        return True
    config = conv.real_time_config if isinstance(conv.real_time_config, dict) else {}
    settings = config.get("settings") or {}
    return settings.get(tag["switch"], True) not in OFF_VALUES


def switched_off(conv, flow: str) -> tuple[str, str]:
    """The transfer reason and line for a switched-off flow, with the emergency number."""
    from functions.policy import emergency_number

    reason, line = SWITCHED_OFF[flow]
    return reason, line.replace("{num}", emergency_number(conv))


def gate(conv, flow: str):
    """None while the flow is on; otherwise the transfer, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff, to_dispatcher

    reason, line = switched_off(conv, flow)
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    if flow == "dispatch":
        return to_dispatcher(conv, reason, line)
    return required_handoff(conv, reason, line)
