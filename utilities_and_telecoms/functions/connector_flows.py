"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the business's billing and CRM system (accounts, balances, payments, outages, fault
reports, home moves and messages).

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
  "account_balance": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your billing and CRM system (e.g. SAP IS-U, Oracle Utilities, Salesforce): find the account by account number or phone, check the name and ZIP code, and return the balance, due date and scheduled payments.",
    "switch": "account_balance_flow_enabled"
  },
  "make_payment": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your billing and CRM system (e.g. SAP IS-U, Oracle Utilities, Salesforce): take a payment from a card or bank account already on file and return a confirmation number.",
    "switch": "make_payment_flow_enabled"
  },
  "report_outage": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your billing and CRM system (e.g. SAP IS-U, Oracle Utilities, Salesforce), or your outage management system: list known outages by ZIP code or postcode with an estimated restore time, and log a fault report with a reference.",
    "switch": "report_outage_flow_enabled"
  },
  "moving_home": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your billing and CRM system (e.g. SAP IS-U, Oracle Utilities, Salesforce): record a move-out date and new address on the account and return a reference.",
    "switch": "moving_home_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your billing and CRM system (e.g. SAP IS-U, Oracle Utilities, Salesforce): create a callback task or case with the caller's name, number and message, and return a reference.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "account_balance": (
        "BALANCE_ENQUIRY",
        "For your balance I'll need to put you through to the team. One moment, please.",
    ),
    "make_payment": (
        "CARD_PAYMENT",
        "To make a payment I'll need to put you through to our billing team. One moment, please.",
    ),
    "report_outage": (
        "FAULT_REPORT",
        "To report that I'll need to put you through to our faults team. One moment, please.",
    ),
    "moving_home": (
        "MOVING_HOME",
        "To set up your move I'll need to put you through to the team. One moment, please.",
    ),
    "take_message": (
        "SPEAK_TO_HUMAN",
        "I'll put you through to the team so you can speak to someone. One moment, please.",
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
    from functions.handoff import required_transfer

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_transfer(conv, reason, line)


# Flows that change or show an account: strict ID&V after the switch.
IDNV_FLOWS = ("account_balance", "make_payment", "moving_home")


def gate(conv, flow: str):
    """The task gate: the transfer when the task is switched off, else, for an account task,
    billing's strict ID&V gate (None once the caller is verified). Outage reports and messages
    need no ID&V."""
    off = switched_off(conv, flow)
    if off or flow not in IDNV_FLOWS:
        return off
    from functions import billing

    return billing.gate(conv, flow)
