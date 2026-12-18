"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the spa's booking system (clients, consultations, open slots, deposit links and messages for the team).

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
from functions import connectors_message

CONNECTOR_FLOWS_JSON = """
{
  "book_consultation": {
    "ready_with": [],
    "suggest": [
      "googleCalendar"
    ],
    "custom_integration": "Your med spa booking software (e.g. Boulevard, Zenoti, Mangomint): find the client, search open consultation slots, book, move or cancel consultations, and send the deposit payment link.",
    "switch": "book_consultation_flow_enabled"
  },
  "reschedule_consultation": {
    "ready_with": [],
    "suggest": [
      "googleCalendar"
    ],
    "custom_integration": "Your med spa booking software (e.g. Boulevard, Zenoti, Mangomint): find the client, search open consultation slots, book, move or cancel consultations, and send the deposit payment link.",
    "switch": "reschedule_consultation_flow_enabled"
  },
  "cancel_consultation": {
    "ready_with": [],
    "suggest": [
      "googleCalendar"
    ],
    "custom_integration": "Your med spa booking software (e.g. Boulevard, Zenoti, Mangomint): find the client, search open consultation slots, book, move or cancel consultations, and send the deposit payment link.",
    "switch": "cancel_consultation_flow_enabled"
  },
  "take_message": {
    "ready_with": [
      "slack"
    ],
    "suggest": [
      "slack"
    ],
    "custom_integration": "Your med spa booking software or team inbox (e.g. Boulevard, Zenoti, Mangomint): create a message or task for the team with the caller's name, number and message, flagged when urgent.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "book_consultation": (
        "BOOKING_UNAVAILABLE",
        "To book a consultation I'll need to put you through to the front desk. One moment please.",
    ),
    "reschedule_consultation": (
        "RESCHEDULE_CONSULTATION",
        "To move your consultation I'll need to put you through to the front desk. One moment please.",
    ),
    "cancel_consultation": (
        "CANCEL_CONSULTATION",
        "For cancellations I'll need to put you through to the front desk. One moment please.",
    ),
    "take_message": (
        "TAKE_MESSAGE",
        "I'll put you through to the front desk, who can help with that. One moment please.",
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
    """None while the flow is on; otherwise the transfer to the front desk, said straight away.
    Out of hours a switched-off message flow never offers a message."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import transfer

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return transfer(conv, reason, line, offer_message=flow != "take_message")


def gate(conv, flow: str, verify: bool = True):
    """The task gate: the transfer when the task is switched off, else (for a task that needs
    it) idnv's identity gate, None once the caller is verified. A new booking or a message
    needs no verification, so its start tool passes verify=False."""
    from functions import idnv

    return switched_off(conv, flow) or (idnv.require(conv, flow) if verify else None)
