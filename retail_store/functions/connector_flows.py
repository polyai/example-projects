"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the store's point of sale (in-store stock and holds) and the store team's inbox (messages).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away, and nothing in the flow runs. The flow stays in the project:
setting the switch back to true (or removing it) brings it back. Turn a switch on for a live
project only once the flow is wired to a real system and tested: attaching a connector does not
wire it.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "check_stock": {
    "ready_with": [],
    "suggest": [
      "shopify"
    ],
    "custom_integration": "Your point of sale or inventory system (e.g. Shopify POS, Lightspeed, Square): find an item by what the caller says, and read this store's in-store stock count, price and next delivery.",
    "switch": "check_stock_flow_enabled"
  },
  "place_hold": {
    "ready_with": [],
    "suggest": [
      "shopify"
    ],
    "custom_integration": "Your point of sale or inventory system (e.g. Shopify POS, Lightspeed, Square): reserve in-store stock for pickup under the caller's name and number, return a hold number, and release the hold when it lapses.",
    "switch": "place_hold_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "slack"
    ],
    "custom_integration": "Your store team's inbox, helpdesk or CRM (e.g. a shared email, Shopify Inbox, a ticketing tool): create a message with the caller's name, number, topic and text, flagged urgent for a product that hurt someone.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "check_stock": (
        "STOCK_CHECK_UNAVAILABLE",
        "To check what we have in the store I'll need to put you through to the store team. "
        "One moment, please.",
    ),
    "place_hold": (
        "HOLD_UNAVAILABLE",
        "To hold an item I'll need to put you through to the store team. One moment, please.",
    ),
    "take_message": (
        "MESSAGE_UNAVAILABLE",
        "To pass that on I'll need to put you through to the store team. One moment, please.",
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
    """The task gate: the transfer when the task is switched off, else None. No identity check:
    nothing in this template reads an existing customer, hold or order."""
    return switched_off(conv, flow)
