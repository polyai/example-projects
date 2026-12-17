"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the brokerage's own systems (its CRM for leads and messages, its agents' calendars, and its
MLS or IDX listings feed).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away, and nothing in the flow runs.
The flow stays in the project: setting the switch back to true (or removing it) brings it back.
Turn a switch on for a live project only once the flow is wired to a real system and tested:
attaching a connector does not wire it.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "buyer_appointment": {
    "ready_with": [],
    "suggest": [
      "calcom",
      "zapierApp"
    ],
    "custom_integration": "Your listings feed and real estate CRM (e.g. an MLS or IDX feed, Follow Up Boss, kvCORE): look up a listing by address or number, search active listings, find an agent's free times, book the showing or buyer call, and create the buyer lead.",
    "switch": "buyer_appointment_flow_enabled"
  },
  "seller_valuation": {
    "ready_with": [],
    "suggest": [
      "calcom",
      "zapierApp"
    ],
    "custom_integration": "Your real estate CRM and agents' calendars (e.g. Follow Up Boss, kvCORE): find an agent's free times, book the valuation visit, and create the seller lead.",
    "switch": "seller_valuation_flow_enabled"
  },
  "urgent_report": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your real estate CRM or alerting (e.g. Follow Up Boss, kvCORE, a paging service): flag the urgent report and alert the managing broker straight away.",
    "switch": "urgent_report_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your real estate CRM or office inbox (e.g. Follow Up Boss, kvCORE): save the caller's message with their name and number for the office.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "buyer_appointment": (
        "BUYER_APPOINTMENT",
        "To book a showing I'll need to put you through to our office. One moment, please.",
    ),
    "seller_valuation": (
        "SELLER_VALUATION",
        "To book a valuation I'll need to put you through to our office. One moment, please.",
    ),
    "urgent_report": (
        "URGENT",
        "I'm putting you through to our team now. One moment, please.",
    ),
    "take_message": (
        "TAKE_MESSAGE",
        "I'll put you through to our office instead. One moment, please.",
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


def gate(conv, flow: str):
    """The task gate: the transfer when the task is switched off, else None. There is no
    identity check in this template: callers are new leads."""
    return switched_off(conv, flow)
