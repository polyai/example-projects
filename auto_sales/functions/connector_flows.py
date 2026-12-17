"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the dealership's systems (the inventory feed or dealer management system, the CRM's sales
calendar and lead inbox, and the payment provider that issues deposit links).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's start tool puts the
caller through to the sales team straight away, and nothing in the flow runs. The flow stays in
the project: setting the switch back to true (or removing it) brings it back. Turn a switch on
for a live project only once the flow is wired to a real system and tested: attaching a
connector does not wire it.

This template has no identity check (it never reads a customer's record), so the gate is the
switch alone.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message

CONNECTOR_FLOWS_JSON = """
{
  "search_inventory": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your inventory feed or dealer management system (e.g. a website inventory feed, VinSolutions, DealerSocket): list the cars on the lot with stock number, year, body type, color, miles, listed price and status (available, sale pending, sold).",
    "switch": "search_inventory_flow_enabled"
  },
  "book_appointment": {
    "ready_with": [],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your CRM's sales calendar (e.g. VinSolutions, DealerSocket, or a calendar fed by your inventory feed): find free test-drive and trade-in appraisal times and book one as a lead appointment.",
    "switch": "book_appointment_flow_enabled"
  },
  "send_deposit_link": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your CRM and payment provider (e.g. VinSolutions or DealerSocket with the dealership's payment provider, checked against your inventory feed): confirm the car is still available and create a secure link for the deposit.",
    "switch": "send_deposit_link_flow_enabled"
  },
  "take_message": {
    "ready_with": [
      "slack"
    ],
    "suggest": [
      "slack",
      "zapierApp"
    ],
    "custom_integration": "Your CRM's lead inbox (e.g. VinSolutions, DealerSocket, or a lead email your inventory feed provider routes): create a lead with the caller's name, number, topic and message for the sales team.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "search_inventory": (
        "INVENTORY_UNAVAILABLE",
        "To check what we have on the lot I'll need to put you through to our sales team. One "
        "moment, please.",
    ),
    "book_appointment": (
        "BOOKING_UNAVAILABLE",
        "To book that visit I'll need to put you through to our sales team. One moment, please.",
    ),
    "send_deposit_link": (
        "DEPOSIT_UNAVAILABLE",
        "To hold a car I'll need to put you through to our sales team. One moment, please.",
    ),
    "take_message": (
        "MESSAGE_UNAVAILABLE",
        "Let me put you through to our sales team instead. One moment, please.",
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


def switched_off(conv, flow: str):
    """None while the flow is on; otherwise the transfer to the sales team, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, line)


def gate(conv, flow: str):
    """The task gate: the transfer when the task is switched off, else None (no ID&V here)."""
    return switched_off(conv, flow)
