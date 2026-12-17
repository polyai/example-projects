"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the agency's systems: the agency management system (clients, policies and claims) and the CRM
or inbox that new-business leads, callbacks and messages go to.

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away, before any identity check, and nothing in the flow runs.
The flow stays in the project: setting the switch back to true (or removing it) brings it back.
Turn a switch on for a live project only once the flow is wired to a real system and tested:
attaching a connector does not wire it.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "report_claim": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your agency management system (e.g. Applied Epic, HawkSoft, EZLynx): find the client and their policies by policy number or phone, and record a first notice of loss on the policy.",
    "switch": "report_claim_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your agency management system (e.g. Applied Epic, HawkSoft, EZLynx) or CRM: add a message or activity for the team, with the caller's name, number and what it's about.",
    "switch": "take_message_flow_enabled"
  },
  "quote_request": {
    "ready_with": [],
    "suggest": [
      "calcom",
      "zapierApp"
    ],
    "custom_integration": "Your agency management system (e.g. Applied Epic, HawkSoft, EZLynx) or CRM: create the new-business lead with its summary, read the licensed agents' free callback times, and book a callback.",
    "switch": "quote_request_flow_enabled"
  },
  "follow_up": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your agency management system (e.g. Applied Epic, HawkSoft, EZLynx) or CRM: create a follow-up task on the prospect for the month they asked to be contacted.",
    "switch": "follow_up_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "report_claim": (
        "REPORT_CLAIM_UNAVAILABLE",
        "To report a claim I'll need to put you through to our claims team. One moment, please.",
    ),
    "take_message": (
        "MESSAGE_UNAVAILABLE",
        "I'll put you through to our team so you can tell them directly. One moment, please.",
    ),
    "quote_request": (
        "NEW_BUSINESS",
        "For a quote I'll need to put you through to one of our licensed agents. One moment, "
        "please.",
    ),
    "follow_up": (
        "QUOTE_FOLLOW_UP",
        "I'll put you through to one of our licensed agents, who can set that up. One moment, "
        "please.",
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


def switched_off(conv, flow: str):
    """None while the flow is on; otherwise the transfer to the team, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, line)


def gate(conv, flow: str, verify: bool = False):
    """The task gate: the transfer when the task is switched off; for a task on a client's
    policy, the strict client check too (None once the caller is verified)."""
    off = switched_off(conv, flow)
    if off or not verify:
        return off
    from functions import clients

    return clients.gate(conv, flow)
