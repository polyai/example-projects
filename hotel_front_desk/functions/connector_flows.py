"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the hotel's property management system (rates and availability, guests, reservations, stays in
house) or, for housekeeping requests and messages, to wherever the team picks them up.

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
  "book_stay": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your property management system (e.g. Cloudbeds, Mews, Opera): look up room types, availability and nightly rates for the dates and guests asked about.",
    "switch": "book_stay_flow_enabled"
  },
  "check_reservation": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your property management system (e.g. Cloudbeds, Mews, Opera): find the guest by phone number or booking reference, and list their upcoming reservations with dates, room and total.",
    "switch": "check_reservation_flow_enabled"
  },
  "cancel_reservation": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your property management system (e.g. Cloudbeds, Mews, Opera): find the guest and their upcoming reservations, and cancel a reservation.",
    "switch": "cancel_reservation_flow_enabled"
  },
  "late_checkout": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your property management system (e.g. Cloudbeds, Mews, Opera): find the guest's current stay and room, and change its checkout time and add any fee to the room.",
    "switch": "late_checkout_flow_enabled"
  },
  "housekeeping": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your property management system or housekeeping app (e.g. Cloudbeds, Mews, Opera): find the guest's current stay and room, and create a housekeeping task for it.",
    "switch": "housekeeping_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Where the front desk picks up messages (e.g. the Cloudbeds, Mews or Opera guest messaging inbox, or an email inbox): save a message with the caller's name, number and what it's about.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "book_stay": (
        "BOOKING_UNAVAILABLE",
        "For a price or a booking I'll need to put you through to the front desk. One moment, "
        "please.",
    ),
    "check_reservation": (
        "CHECK_RESERVATION",
        "To check your reservation I'll need to put you through to the front desk. One moment, "
        "please.",
    ),
    "cancel_reservation": (
        "CANCEL_RESERVATION",
        "For cancellations I'll need to put you through to the front desk. One moment, please.",
    ),
    "late_checkout": (
        "LATE_CHECKOUT",
        "For a late checkout I'll need to put you through to the front desk. One moment, please.",
    ),
    "housekeeping": (
        "HOUSEKEEPING",
        "For housekeeping I'll need to put you through to the front desk. One moment, please.",
    ),
    "take_message": (
        "TAKE_MESSAGE",
        "I'll put you through to the front desk so you can speak to them directly. One moment, "
        "please.",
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
    """None while the flow is on; otherwise the transfer to the front desk, said straight away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, line = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    if conv.current_flow:
        conv.exit_flow()
    return required_handoff(conv, reason, line)


def gate(conv, flow: str, verify: bool = True):
    """The task gate: the transfer when the flow is switched off, else (for a task on an
    existing reservation or stay) idnv's identity gate. None when the task can go ahead."""
    off = switched_off(conv, flow)
    if off or not verify:
        return off
    from functions import idnv, stays

    gate = idnv.require(conv, flow, caller_id_question=stays.CALLER_ID_QUESTION)
    return stays.idnv_wording(gate) if gate else None
