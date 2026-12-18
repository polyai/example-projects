"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the business's dispatch or booking system (customers, visits and arrival windows).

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
  "schedule_appointment": {
    "ready_with": [],
    "suggest": [
      "googleCalendar",
      "zohoBookings"
    ],
    "custom_integration": "Your job-management or booking system: find the customer's visits, search open arrival windows, and book, move or cancel a visit.",
    "switch": "schedule_appointment_flow_enabled"
  },
  "confirm_appointment": {
    "ready_with": [],
    "suggest": [
      "googleCalendar",
      "zohoBookings"
    ],
    "custom_integration": "Your job-management or booking system: find the customer's visits, search open arrival windows, and book, move or cancel a visit.",
    "switch": "confirm_appointment_flow_enabled"
  },
  "reschedule_appointment": {
    "ready_with": [],
    "suggest": [
      "googleCalendar",
      "zohoBookings"
    ],
    "custom_integration": "Your job-management or booking system: find the customer's visits, search open arrival windows, and book, move or cancel a visit.",
    "switch": "reschedule_appointment_flow_enabled"
  },
  "cancel_appointment": {
    "ready_with": [],
    "suggest": [
      "googleCalendar",
      "zohoBookings"
    ],
    "custom_integration": "Your job-management or booking system: find the customer's visits, search open arrival windows, and book, move or cancel a visit.",
    "switch": "cancel_appointment_flow_enabled"
  },
  "account_number": {
    "ready_with": [],
    "suggest": [
      "salesforce"
    ],
    "custom_integration": "Your customer records: find the customer and read their account number.",
    "switch": "account_number_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "schedule_appointment": (
        "SCHEDULE_APPOINTMENT",
        "To book a visit I'll need to put you through to the team. One moment, please.",
    ),
    "confirm_appointment": (
        "CONFIRM_APPOINTMENT",
        "To check on your visit I'll need to put you through to the team. One moment, please.",
    ),
    "reschedule_appointment": (
        "RESCHEDULE_APPOINTMENT",
        "To move your visit I'll need to put you through to the team. One moment, please.",
    ),
    "cancel_appointment": (
        "CANCEL_APPOINTMENT",
        "For cancellations I'll need to put you through to the team. One moment, please.",
    ),
    "account_number": (
        "ACCOUNT_NUMBER",
        "For your account number I'll need to put you through to the team. One moment, please.",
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
    from functions.handoff import required_handoff

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, line, "CUSTOMER_CARE")


def gate(conv, resume: str):
    """The task gate: the transfer when the task is switched off, else idnv's identity gate
    (None once the caller is verified)."""
    from functions import idnv

    return switched_off(conv, resume) or idnv.require(conv, resume)
