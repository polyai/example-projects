"""Flows that need the firm's own system, and the switch that turns each one off.

Consultations book through Cal.com once it is attached (functions/connectors_calendar.py): in
pre-release and live, only the times Cal.com has free are offered and each booking is made there.
Everything else, and consultations with no Cal.com attached, runs on the mock data in
functions/api_client.py until it is wired to the firm's calendar, practice-management system or
alerts.

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow: Cal.com for book_consultation.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a firm whose
  system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the front desk straight away (or, with no handoff number, tells them how to reach the
office), and nothing in the flow runs. Danger still gets the emergency line first. The flow stays in
the project: setting the switch back to true (or removing it) brings it back.
Turn a switch on for a live project only once the flow is wired to a real system and tested:
attaching a connector wires only the flows that list it under ready_with.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "book_consultation": {
    "ready_with": [
      "calcom"
    ],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your attorneys' calendar or legal intake system (e.g. Clio Grow, Lawmatics, MyCase): search free consultation times, book a consultation, and create the intake with the caller's name, number, matter and the other party's name for the conflict check.",
    "switch": "book_consultation_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your practice-management system (e.g. Clio, MyCase, PracticePanther): create a message or task for the named attorney or role with the caller's name, number and message.",
    "switch": "take_message_flow_enabled"
  },
  "urgent_matter": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your on-call alerts (e.g. a text to the on-call attorney, Slack, a practice-management task marked urgent): send an urgent flag with the situation, the caller's name, a number for the file and the key facts, and update it on a correction.",
    "switch": "urgent_matter_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the handoff reason, and what the agent can't do, for the line
# said as the transfer starts or as the caller is told how to reach the office.
SWITCHED_OFF = {
    "book_consultation": (
        "BOOK_CONSULTATION",
        "I can't book consultations on this line",
    ),
    "take_message": ("TAKE_MESSAGE", "I can't take messages on this line"),
    "urgent_matter": ("URGENT_MATTER", "I can't flag urgent matters on this line"),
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
    """None while the flow is on; otherwise the transfer to the front desk, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, what = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, what)


def gate(conv, flow: str):
    """The task gate: the transfer when the task is switched off, else None. This template has
    no ID&V: nothing it does reads or changes an existing client's record."""
    return switched_off(conv, flow)
