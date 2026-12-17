"""Flows that need the business's own system, and the switch that turns each one off.

Tours book through Cal.com once it is attached (functions/connectors_calendar.py): in
pre-release and live, only the tour times Cal.com has free are offered and each tour is booked
there. Everything else, and tours with no Cal.com attached, runs on the mock data in
functions/api_client.py until it is wired to the venue's systems (its event booking CRM, tour
calendar and events inbox).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow: Cal.com for book_tour.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away, and nothing in the flow runs. There is no identity check in
this template. The flow stays in the project: setting the switch back to true (or removing it)
brings it back. Turn a switch on for a live project only once the flow is wired to a real
system and tested: attaching a connector wires only the flows that list it under ready_with.

Event-day alerts (alert_event_manager) are safety, not a flow: never gated.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message

CONNECTOR_FLOWS_JSON = """
{
  "event_hold": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your event booking CRM (e.g. Tripleseat, Perfect Venue): check a date's availability by space, place and release a tentative hold, and create the event lead with the caller's name, number, guest count and event type.",
    "switch": "event_hold_flow_enabled"
  },
  "book_tour": {
    "ready_with": [
      "calcom"
    ],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your tour calendar or event CRM (e.g. Tripleseat, Perfect Venue, a shared calendar): list free tour times for a day and book the tour with the caller's name and number.",
    "switch": "book_tour_flow_enabled"
  },
  "take_message": {
    "ready_with": [
      "slack"
    ],
    "suggest": [
      "slack",
      "zapierApp"
    ],
    "custom_integration": "Your events inbox or event CRM (e.g. Tripleseat, Perfect Venue, a shared email inbox): save the caller's message with their name, number and topic for the events team.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "event_hold": (
        "EVENT_INQUIRY",
        "To check or hold a date I'll need to put you through to our events team. One moment, "
        "please.",
    ),
    "book_tour": (
        "TOUR",
        "To book a tour I'll need to put you through to our events team. One moment, please.",
    ),
    "take_message": (
        "TAKE_MESSAGE",
        "I'll put you through to our events team instead. One moment, please.",
    ),
}

OFF_VALUES = (False, "false", "False", "off", "0", 0)

# Flows that run in pre-release and live only while a message can be delivered: a ready_with
# connector attached and message_channel set (connectors_message.resolve). Otherwise the
# caller would hear the message was taken while it stays on the call.
DELIVERY_FLOWS = ("take_message",)


@func_description("[UTIL] Connector flow tags and switches, not callable directly")
def connector_flows(conv: Conversation):
    return "Connector flow tags and switches."


def flow_enabled(conv, flow: str) -> bool:
    """False when real-time config switches this tagged flow off, or, in pre-release and live,
    when a delivery flow has nothing to deliver through."""
    tag = CONNECTOR_FLOWS.get(flow)
    if not tag:
        return True
    live = (getattr(conv, "env", "") or "").lower() in connectors_message.LIVE_ENVS
    if flow in DELIVERY_FLOWS and live and connectors_message.resolve(conv) is None:
        return False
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
    """The task gate: the transfer when the task is switched off, else None. There is no
    identity check in this template: it never reads or changes an existing booking."""
    return switched_off(conv, flow)
