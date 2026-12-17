"""Flows that need the business's own system, and the switch that turns each one off.

Campus tours book through Cal.com once it is attached (functions/connectors_calendar.py): in
pre-release and live, only the tour times Cal.com has free are offered and each tour is booked
there. Everything else (open days included), and tours with no Cal.com attached, runs on the
mock data in functions/api_client.py until it is wired to
the school's student information system or CRM (students, enquiries, visits, absences and
messages for the office team).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow: Cal.com for book_tour's campus tours.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away, before any identity check, and nothing in the flow runs.
The flow stays in the project: setting the switch back to true (or removing it) brings it back.
Turn a switch on for a live project only once the flow is wired to a real system and tested:
attaching a connector wires only the flows that list it under ready_with.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "course_enquiry": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your student information system or CRM (e.g. PowerSchool, Ellucian, Salesforce Education Cloud): create an enquiry or lead with the caller's name, number, the course they're interested in and when they'd like to start.",
    "switch": "course_enquiry_flow_enabled"
  },
  "book_tour": {
    "ready_with": [
      "calcom"
    ],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your admissions calendar or CRM (e.g. PowerSchool, Ellucian, Salesforce Education Cloud): list free campus tour and open-day times, and book one with the caller's name and number.",
    "switch": "book_tour_flow_enabled"
  },
  "report_absence": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your student information system (e.g. PowerSchool, Ellucian, Salesforce Education Cloud): find the student by the contact number on their record, and record an absence with the days and a reason category.",
    "switch": "report_absence_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your CRM, help desk or the office inbox (e.g. PowerSchool, Ellucian, Salesforce Education Cloud): save a message with the caller's name, number, topic and what it's about.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "course_enquiry": (
        "COURSE_ENQUIRY",
        "For course enquiries I'll need to put you through to the office. One moment, please.",
    ),
    "book_tour": (
        "BOOK_VISIT",
        "To book a visit I'll need to put you through to the office. One moment, please.",
    ),
    "report_absence": (
        "REPORT_ABSENCE",
        "To report an absence I'll need to put you through to the office. One moment, please.",
    ),
    "take_message": (
        "TAKE_MESSAGE",
        "I'll put you through to the office, who can help. One moment, please.",
    ),
}

OFF_VALUES = (False, "false", "False", "off", "0", 0)
# Tasks that need the caller verified (lax ID&V) first, and the caller ID question they ask.
NEEDS_VERIFICATION = ("report_absence",)
CALLER_ID_QUESTION = (
    "Is the number you're calling from the one on the student's record?"
)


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


def gate(conv, resume: str):
    """The task gate: the transfer when the task is switched off, else (for a task that needs
    the caller verified) idnv's identity gate. None once the task can go ahead."""
    from functions import idnv

    off = switched_off(conv, resume)
    if off or resume not in NEEDS_VERIFICATION:
        return off
    said = idnv.require(conv, resume, caller_id_question=CALLER_ID_QUESTION)
    if isinstance(said, str):
        # The record is the student's, and the caller is usually a parent: say whose number.
        said = said.replace(
            "ask for the phone number on their account.",
            "ask for the contact phone number on the student's record, and the student's name.",
        )
    return said
