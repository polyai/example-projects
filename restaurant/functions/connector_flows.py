"""Flows that need an outside system, and the switch that turns each one off.

The booking flows need the reservation system (OpenTable); take_order needs the point of sale
and take_message the manager's inbox, neither wired yet (functions/takeout_client.py).

CONNECTOR_FLOWS_JSON tags each flow that reads or writes through an outside system:
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors (see functions/provider_utils.py). Attaching one, and selecting the
  restaurant, is enough to run the flow.
- "suggest": other connectors worth suggesting for the flow. Each still has to be wired in and
  tested before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's start tool puts the
caller through to the restaurant team straight away, and the flow's own tools do the same if
the flow is reached another way. The flow stays in the project: setting the switch back to
true (or removing it) brings it back. A project that goes live without OpenTable should have
the booking switches off.

The platform writes these switches when the user finishes or skips the connector step and again
before go-live: a flow with none of its `ready_with` connectors attached is switched off in
sandbox, pre-release and live, and one it switched off comes back on once such a connector is
deployed. OpenTable calls go through the attached connector, conv.connectors.opentable
(functions/provider_utils.py). Only a project without the connector that sets
settings.opentable_via_integration uses its `opentable_api` secret instead, through the runtime
integration (enterprise clusters); such a project's booking switches must stay on. take_order and take_message have no `ready_with` connector, so they run on mock data
(functions/takeout_client.py) while the agent is built and are switched off at go-live. Turn
one back on for a live project only once it is wired to a real system and tested: attaching a
suggested connector does not wire it.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "make_booking": {
    "ready_with": [
      "opentable"
    ],
    "suggest": [],
    "custom_integration": "Your reservation system: check availability, hold a table and create the booking.",
    "switch": "make_booking_flow_enabled"
  },
  "confirm_cancel_modify_booking": {
    "ready_with": [
      "opentable"
    ],
    "suggest": [],
    "custom_integration": "Your reservation system: find the caller's bookings by phone number, and change or cancel one.",
    "switch": "confirm_cancel_modify_booking_flow_enabled"
  },
  "large_party": {
    "ready_with": [
      "opentable"
    ],
    "suggest": [],
    "custom_integration": "Your events system: log a private dining or event enquiry for the events team.",
    "switch": "large_party_flow_enabled"
  },
  "take_order": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your restaurant point of sale (e.g. Toast, Square, Clover): read the menu with prices, sizes and modifiers, create a pickup order for today with the caller's name, number and any allergy note, and create a secure payment link for it.",
    "switch": "take_order_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "slack"
    ],
    "custom_integration": "Your manager's inbox, helpdesk or CRM (e.g. a shared email, a ticketing tool): create a message with the caller's name, number, topic and text, flagged urgent for an allergic reaction.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# The transfer reason used when each flow is switched off.
SWITCHED_OFF = {
    "make_booking": "make_booking_disabled",
    "confirm_cancel_modify_booking": "manage_booking_disabled",
    "large_party": "large_party_inquiry_disabled",
    "take_order": "take_order_disabled",
    "take_message": "take_message_disabled",
}

OFF_VALUES = (False, "false", "False", "off", "0", 0)

# Large-party handling that needs no outside system, so the large_party switch never applies.
NO_SYSTEM_LARGE_PARTY = ("email", "restaurant")


@func_description("[UTIL] Connector flow tags and switches, not callable directly")
def connector_flows(conv: Conversation):
    return "Connector flow tags and switches."


def flow_enabled(conv, flow: str) -> bool:
    """False only when real-time config switches this tagged flow off."""
    tag = CONNECTOR_FLOWS.get(flow)
    if not tag:
        return True
    if flow == "large_party":
        # Imported here: config_utils imports this module (circular import).
        from functions.config_utils import get_large_party_service_type

        # Email (the platform sends it) and a transfer to the restaurant (also what blank
        # handling does) need no outside system, so the switch doesn't apply to them.
        # OpenTable and Tripleseat do.
        if get_large_party_service_type(conv) in NO_SYSTEM_LARGE_PARTY:
            return True
    config = conv.real_time_config
    config = config if isinstance(config, dict) else {}
    settings = config.get("settings") or {}
    if not isinstance(settings, dict):
        return True
    return settings.get(tag["switch"], True) not in OFF_VALUES


def switched_off(conv, flow: str):
    """None while the flow is on; otherwise transfer_call's result for the switched-off reason.

    A flow function that gets a result leaves its flow before returning it.
    """
    if flow_enabled(conv, flow):
        return None
    # Imported here: transfer_call imports this module (circular import).
    from functions.transfer_call import _transfer_required

    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return _transfer_required(conv, SWITCHED_OFF[flow])
