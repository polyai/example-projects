"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the business's card platform (members, cards, transactions, disputes and limits).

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
  "activate_card": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your card platform: find the member's new card and activate it.",
    "switch": "activate_card_flow_enabled"
  },
  "check_cards": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your card platform: list the member's cards with their status and recent declines.",
    "switch": "check_cards_flow_enabled"
  },
  "dispute_transaction": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your card platform: list recent transactions and open a dispute on one.",
    "switch": "dispute_transaction_flow_enabled"
  },
  "freeze_card": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your card platform: freeze or unfreeze a card.",
    "switch": "freeze_card_flow_enabled"
  },
  "manage_limits": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your card platform: read a card's limits and change them.",
    "switch": "manage_limits_flow_enabled"
  },
  "report_card": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your card platform: block a lost or stolen card and order a replacement.",
    "switch": "report_card_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "activate_card": (
        "CARD_ACTIVATION",
        "To activate your card I'll need to put you through to the team. One moment, please.",
    ),
    "check_cards": (
        "CARD_DECLINED",
        "To check your card I'll need to put you through to the team. One moment, please.",
    ),
    "dispute_transaction": (
        "TRANSACTION_DISPUTE",
        "To dispute a charge I'll need to put you through to our disputes team. One moment, please.",
    ),
    "freeze_card": (
        "FREEZE_CARD",
        "To freeze or unfreeze a card I'll need to put you through to the team. One moment, please.",
    ),
    "manage_limits": (
        "CARD_LIMITS",
        "To change your card limits I'll need to put you through to the team. One moment, please.",
    ),
    "report_card": (
        "CARD_LOST_STOLEN",
        "",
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
    if not isinstance(settings, dict):
        return True
    return settings.get(tag["switch"], True) not in OFF_VALUES


def switched_off(conv, flow: str):
    """None while the flow is on; otherwise the transfer to the team, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import transfer

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return transfer(conv, reason, line)
