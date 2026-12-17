"""Flows that need the business's own system, and the switch that turns each one off.

Visits book through Cal.com once it is attached (functions/connectors_calendar.py): in
pre-release and live, only the arrival windows Cal.com has free are offered and each booking is
made there. Everything else, and visits with no Cal.com attached, runs on the mock data in
functions/api_client.py until it is wired to the business's dispatch or job-management system,
its on-call alerting (urgent reports) and its office inbox (messages).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow: Cal.com for book_visit.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away, and nothing in the flow runs. The flow stays in the project:
setting the switch back to true (or removing it) brings it back. Turn a switch on for a live
project only once the flow is wired to a real system and tested: attaching a connector wires
only the flows that list it under ready_with.

The urgent report is gated where it writes (report_emergency), not where it starts: the safety
step is always said first, whatever the switch.

There is no ID&V gate: every flow serves new callers, and nothing reads an existing customer or
booking.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "book_visit": {
    "ready_with": [
      "calcom"
    ],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your field-service or job-management system (e.g. ServiceTitan, Housecall Pro, Jobber): search open arrival windows and book a repair visit or estimate for a new customer, with the trade, the problem, the address and the caller's number.",
    "switch": "book_visit_flow_enabled"
  },
  "urgent_report": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your field-service or job-management system (e.g. ServiceTitan, Housecall Pro, Jobber), or your on-call alerting: create an urgent job or alert for the on-call technician with the hazard, the address and the caller's number.",
    "switch": "urgent_report_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your field-service or job-management system (e.g. ServiceTitan, Housecall Pro, Jobber), CRM or office inbox: log a message or lead with the caller's name, number and message.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "book_visit": (
        "BOOKING_UNAVAILABLE",
        "To book a visit I'll need to put you through to the office. One moment, please.",
    ),
    "urgent_report": (
        "URGENT_REPORT",
        "I'll put you through to the office now so they can help with this. One moment, please.",
    ),
    "take_message": (
        "MESSAGE",
        "To leave a message I'll need to put you through to the office. One moment, please.",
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
    """The task gate: the transfer when the task is switched off, else None. No identity
    check: these flows are for new callers."""
    return switched_off(conv, flow)
