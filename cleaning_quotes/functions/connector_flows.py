"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the business's booking system (crew arrival windows and bookings), the owner's urgent alerts
(urgent reports) and its office inbox (messages).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the team straight away, and nothing in the flow runs. The flow stays in the project:
setting the switch back to true (or removing it) brings it back. Turn a switch on for a live
project only once the flow is wired to a real system and tested: attaching a connector does not
wire it.

The urgent report is gated where it would flag (start_urgent and report_urgent), after the
safety step: the safety step is always said first, whatever the switch.

There is no ID&V gate: every flow serves new callers, and nothing reads an existing customer or
booking.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "quote_and_book": {
    "ready_with": [],
    "suggest": [
      "googleCalendar"
    ],
    "custom_integration": "Your cleaning booking system (e.g. Jobber, ZenMaid, Launch27): search open crew arrival windows and book a clean with its type, the home's size, any plan and add-ons, the price quoted, the address, access and the caller's number.",
    "switch": "quote_and_book_flow_enabled"
  },
  "urgent_report": {
    "ready_with": [],
    "suggest": [
      "slack"
    ],
    "custom_integration": "Your cleaning booking system (e.g. Jobber, ZenMaid, Launch27) or the owner's alert line: create an urgent alert with what happened and the caller's name and number.",
    "switch": "urgent_report_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "slack"
    ],
    "custom_integration": "Your cleaning booking system (e.g. Jobber, ZenMaid, Launch27), CRM or office inbox: log a message with the caller's name, number and message.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts
# (blank uses the reason's own line).
SWITCHED_OFF = {
    "quote_and_book": (
        "BOOKING_UNAVAILABLE",
        "For a price or a booking I'll need to put you through to the office. One moment, please.",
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
