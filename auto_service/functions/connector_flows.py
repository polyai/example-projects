"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the repair shop's management system (customers, repair orders, service bookings) or its inbox.

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's start tool (and the
repair status entry step) puts the caller through to the service desk straight away, before any
identity check, and nothing in the flow runs. A tow-in switched off still says the
do-not-drive line first. The flow stays in the project: setting the switch back to true (or
removing it) brings it back. Turn a switch on for a live project only once the flow is wired
to a real system and tested: attaching a connector does not wire it.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "book_service": {
    "ready_with": [],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your shop management system (e.g. Tekmetric, Shopmonkey, Mitchell 1): find open service slots, and book an appointment with the customer, the car and the work needed.",
    "switch": "book_service_flow_enabled"
  },
  "tow_in": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your shop management system (e.g. Tekmetric, Shopmonkey, Mitchell 1): create a tow-in job with the customer, the car and the warning sign, and alert the service desk.",
    "switch": "tow_in_flow_enabled"
  },
  "repair_status": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your shop management system (e.g. Tekmetric, Shopmonkey, Mitchell 1): find the customer by phone number and read their open repair orders, with the status, total and any estimate awaiting approval.",
    "switch": "repair_status_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your shop management system or inbox (e.g. Tekmetric, Shopmonkey, Mitchell 1, a shared email inbox): save a message with the caller's name, number and what it's about.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "book_service": (
        "BOOKING_UNAVAILABLE",
        "To book a service I'll need to put you through to the service desk. One moment, please.",
    ),
    "tow_in": (
        "TOW_IN_UNAVAILABLE",
        "Please don't drive the car, not even a short way: it needs to come in on a tow truck. "
        "If anyone is hurt or there's a fire, call {emergency_number} now. I'll put you through "
        "to the service desk to arrange the tow. One moment, please.",
    ),
    "repair_status": (
        "REPAIR_STATUS_UNAVAILABLE",
        "To check on your car I'll need to put you through to the service desk. One moment, "
        "please.",
    ),
    "take_message": (
        "MESSAGE_UNAVAILABLE",
        "I'll put you through to the service desk so they can help. One moment, please.",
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


def switched_off(conv, flow: str) -> tuple[str, str]:
    """The transfer reason and line for a switched-off flow, with the emergency number."""
    from functions.policy import emergency_number

    reason, line = SWITCHED_OFF[flow]
    return reason, line.format(emergency_number=emergency_number(conv))


def gate(conv, flow: str):
    """None while the flow is on; otherwise the transfer to the service desk, said straight
    away."""
    if flow_enabled(conv, flow):
        return None
    from functions.handoff import required_handoff

    reason, line = switched_off(conv, flow)
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    result = required_handoff(conv, reason, line)
    if flow == "tow_in" and isinstance(result, str):
        # No one to put them through to: the do-not-drive line still comes first.
        import functions.service as shop

        return (
            f'DO NOT DRIVE. Say first, with nothing before it: "{shop.do_not_drive_line(conv)}" '
            f"Then: {result}"
        )
    return result
