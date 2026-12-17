"""Flows that need the firm's own system, and the switch that turns each one off.

Meetings book through Cal.com once it is attached (functions/connectors_calendar.py): in
pre-release and live, only the times Cal.com has free are offered and each booking is made there.
Everything else, and meetings with no Cal.com attached, runs on the mock data in
functions/api_client.py until it is wired to the firm's practice-management system, calendar,
email sender or inbox.

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow: Cal.com for book_appointment.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the office straight away (or, with no handoff number, tells them how to reach us), and
nothing in the flow runs. The flow stays in the project: setting the switch back to true (or
removing it) brings it back. Turn a switch on for a live project only once the flow is wired to
a real system and tested: attaching a connector wires only the flows that list it under
ready_with.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "book_appointment": {
    "ready_with": [
      "calcom"
    ],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your practice-management system or calendar (e.g. TaxDome, Karbon, Canopy): search the preparers' free meeting times and book a meeting with the caller's name, number and meeting format.",
    "switch": "book_appointment_flow_enabled"
  },
  "document_checklist": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your email sender or client portal (e.g. TaxDome, Karbon, Canopy): email the caller the document checklist for their kind of meeting.",
    "switch": "document_checklist_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your practice inbox or practice-management system (e.g. TaxDome, Karbon, Canopy): save the caller's message with who it's for, their name, their number and whether it's urgent.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the handoff reason, and what the agent can't do, for the line
# said as the transfer starts or as the caller is told how to reach us.
SWITCHED_OFF = {
    "book_appointment": ("BOOK_APPOINTMENT", "I can't book meetings on this line"),
    "document_checklist": (
        "DOCUMENT_CHECKLIST",
        "I can't send document checklists on this line",
    ),
    "take_message": ("TAKE_MESSAGE", "I can't take messages on this line"),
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
    """None while the flow is on; otherwise the transfer to the office, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, what = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, what)


def gate(conv, flow: str):
    """The task gate: the transfer when the task is switched off, else None. This template has
    no ID&V: nothing it does reads or changes an existing client record."""
    return switched_off(conv, flow)
