"""Flows that need the business's own system, and the switch that turns each one off.

Tours book through Cal.com once it is attached (functions/connectors_calendar.py): in
pre-release and live, only the tour times Cal.com has free are offered and each tour is booked
there. Everything else, and tours with no Cal.com attached, runs on the mock data in
functions/api_client.py until it is wired to the center's childcare management system (rooms,
places, the waitlist, tours and messages for the director).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow: Cal.com for book_tour.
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
  "place_inquiry": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your childcare management system (e.g. Brightwheel, Procare): read the rooms by age, weekly fees and open places for a start month, and add a family to the waitlist with the parent's name, number, the child's birth or due date, room, schedule and start month.",
    "switch": "place_inquiry_flow_enabled"
  },
  "book_tour": {
    "ready_with": [
      "calcom"
    ],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your tour calendar or childcare management system (e.g. Brightwheel, Procare): list free tour times, and book a tour with the parent's name and number.",
    "switch": "book_tour_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your childcare management system's messaging or the director's inbox (e.g. Brightwheel, Procare): save a message with the caller's name, number, topic and what it's about.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "place_inquiry": (
        "PLACE_INQUIRY",
        "For places and the waitlist I'll need to put you through to the front desk. One "
        "moment, please.",
    ),
    "book_tour": (
        "BOOK_TOUR",
        "To book a tour I'll need to put you through to the front desk. One moment, please.",
    ),
    "take_message": (
        "TAKE_MESSAGE",
        "I'll put you through to the front desk, who can help. One moment, please.",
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
    """The task gate: the transfer when the task is switched off, else None. No task here
    needs an identity check."""
    return switched_off(conv, flow)
