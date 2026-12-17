"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the gym's membership and class booking system (members, plans, classes, freezes, cancellations
and messages for the club team).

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
  "book_class": {
    "ready_with": [],
    "suggest": [
      "calcom"
    ],
    "custom_integration": "Your membership and class booking system (e.g. Mindbody, Glofox, ABC Fitness): find the member by phone number and their plan, list the class timetable with free spaces, and book a class for a member or a first-time visitor.",
    "switch": "book_class_flow_enabled"
  },
  "join_plan": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your membership system or CRM (e.g. Mindbody, Glofox, ABC Fitness): record a new-member lead with the caller's name, number and the plan they want, or send them the online join link.",
    "switch": "join_plan_flow_enabled"
  },
  "freeze_membership": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your membership system (e.g. Mindbody, Glofox, ABC Fitness): find the member by phone number, read their billing date and freeze months used, and freeze the membership from the next billing date.",
    "switch": "freeze_membership_flow_enabled"
  },
  "cancel_membership": {
    "ready_with": [],
    "suggest": [],
    "custom_integration": "Your membership system (e.g. Mindbody, Glofox, ABC Fitness): find the member by phone number, read their plan and billing date, and cancel the membership (or change the plan when a retention offer is accepted).",
    "switch": "cancel_membership_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "zapierApp"
    ],
    "custom_integration": "Your CRM, help desk or team inbox (e.g. the messaging in Mindbody, Glofox or ABC Fitness): save a message with the caller's name, number, topic and an urgent flag for injuries.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the transfer reason, and the line said as the transfer starts.
SWITCHED_OFF = {
    "book_class": (
        "BOOK_CLASS",
        "To book a class I'll need to put you through to the front desk. One moment, please.",
    ),
    "join_plan": (
        "JOIN",
        "To join I'll need to put you through to the front desk. One moment, please.",
    ),
    "freeze_membership": (
        "FREEZE_MEMBERSHIP",
        "To freeze your membership I'll need to put you through to the front desk. One moment, "
        "please.",
    ),
    "cancel_membership": (
        "CANCEL_MEMBERSHIP",
        "To cancel your membership I'll need to put you through to the front desk. One moment, "
        "please.",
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


def gate(conv, resume: str, verify: bool = True):
    """The task gate: the transfer when the task is switched off, else (for a task that needs
    a verified member) idnv's identity gate. None once the task can go ahead."""
    from functions import idnv

    off = switched_off(conv, resume)
    if off or not verify:
        return off
    return idnv.require(conv, resume)
