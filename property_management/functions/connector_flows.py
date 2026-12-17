"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the property manager's systems: the property management system (homes to let, residents, the
building roster, work orders), a tour calendar, and the office inbox for messages.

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

Emergencies are not tagged and have no switch: the safety step and the on-call transfer always
run, and a failed work-order write never stops them.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "check_availability": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your property management or leasing system (e.g. Entrata, Yardi, AppFolio, Buildium): homes free by floor plan and move-in date, and each floor plan's rent range.",
    "switch": "check_availability_flow_enabled"
  },
  "book_tour": {
    "ready_with": [],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your property management or leasing system (e.g. Entrata, Yardi, AppFolio, Buildium): find free tour times and book a tour with the prospect's name, number and the size of home.",
    "switch": "book_tour_flow_enabled"
  },
  "report_repair": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your property management system (e.g. AppFolio, Buildium, Yardi, Entrata): check the building and apartment, and create a work order with the problem, priority, entry permission, pets and contact number.",
    "switch": "report_repair_flow_enabled"
  },
  "ticket_status": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your property management system (e.g. AppFolio, Buildium, Yardi, Entrata): find the resident by phone number and name, and read their work orders and visit times.",
    "switch": "ticket_status_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your office inbox, CRM or property management system (e.g. AppFolio, Buildium, Yardi, Entrata): save the message with the caller's name, number, apartment and topic.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "check_availability": (
        "CHECK_AVAILABILITY",
        "For homes and availability I'll need to put you through to our leasing team. One "
        "moment, please.",
    ),
    "book_tour": (
        "BOOK_TOUR",
        "To book a tour I'll need to put you through to our leasing team. One moment, please.",
    ),
    "report_repair": (
        "REPORT_REPAIR",
        "To report a repair I'll need to put you through to the office. One moment, please.",
    ),
    "ticket_status": (
        "TICKET_STATUS",
        "To check on a work order I'll need to put you through to the office. One moment, please.",
    ),
    "take_message": (
        "TAKE_MESSAGE",
        "I'll put you through to the office instead. One moment, please.",
    ),
}

# Flows that read a resident's record: verified (lax) before they run.
VERIFIED_FLOWS = ("ticket_status",)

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
    """The task gate: the transfer when the task is switched off; then, for a flow that reads
    a resident's record, idnv's identity gate (None once the caller is verified)."""
    off = switched_off(conv, flow)
    if off or flow not in VERIFIED_FLOWS:
        return off
    from functions import idnv

    return idnv.require(conv, flow, caller_id_question=CALLER_ID_QUESTION)


CALLER_ID_QUESTION = "Is the number you're calling from the one on your tenant record?"
