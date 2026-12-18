"""Flows that need the business's own system, and the switch that turns each one off.

Every flow tagged here runs on the mock data in functions/api_client.py until it is wired to
the business's CRM and demo calendar (leads and demos), helpdesk (support tickets) or inbox
(messages).

CONNECTOR_FLOWS_JSON tags each flow (or task with no flow of its own):
- "ready_with": connectors this project's code already calls, by their name under
  conv.connectors. Attaching one is enough to run the flow. Empty here: no flow is wired yet.
- "suggest": connectors worth suggesting for the flow. Each still has to be wired in and tested
  before the flow uses it.
- "custom_integration": what a custom API integration has to do for the flow, for a business
  whose system is not in the connector catalogue.
- "switch": the flow's on/off key under `settings` in real-time config.

A switch is on unless real-time config sets it to false. Off, the flow's entry puts the caller
through to the sales or support team straight away (or, with no handoff number, tells them how to
reach us), and nothing in the flow runs. The flow
stays in the project: setting the switch back to true (or removing it) brings it back.
Turn a switch on for a live project only once the flow is wired to a real system and tested:
attaching a connector does not wire it.

Keep CONNECTOR_FLOWS_JSON plain JSON: the platform reads it from this file.
"""

import json

from _gen import *  # <AUTO GENERATED>

CONNECTOR_FLOWS_JSON = """
{
  "sales_enquiry": {
    "ready_with": [],
    "suggest": [
      "googleCalendar",
      "salesforce"
    ],
    "custom_integration": "Your CRM and demo calendar (e.g. HubSpot, Salesforce, Cal.com, Calendly): create a lead with the caller's name, company, email or number and what they need, and book a demo slot with an invite to their email.",
    "switch": "sales_enquiry_flow_enabled"
  },
  "support_ticket": {
    "ready_with": [],
    "suggest": [
      "zendesk",
      "freshdesk"
    ],
    "custom_integration": "Your helpdesk (e.g. Zendesk, Freshdesk, Intercom, Jira Service Management): create a ticket with the caller's name, account email, the issue and its urgency, and return its reference.",
    "switch": "support_ticket_flow_enabled"
  },
  "take_message": {
    "ready_with": [],
    "suggest": [
      "slack"
    ],
    "custom_integration": "Your inbox, CRM or team chat (e.g. Gmail, HubSpot, Slack): save the caller's message with who it's for (billing, partnerships, press, careers or the team), their name and their number.",
    "switch": "take_message_flow_enabled"
  }
}
"""
CONNECTOR_FLOWS: dict = json.loads(CONNECTOR_FLOWS_JSON)

# When a flow is switched off: the handoff reason, what the agent can't do (for the line said
# as the transfer starts or as the caller is told how to reach us), and where a transfer goes.
SWITCHED_OFF = {
    "sales_enquiry": (
        "SALES_ENQUIRY",
        "I can't take sales enquiries on this line",
        "sales",
    ),
    "support_ticket": (
        "SUPPORT_TICKET",
        "I can't log support tickets on this line",
        "support",
    ),
    "take_message": ("TAKE_MESSAGE", "I can't take messages on this line", "support"),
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

    reason, what, destination = SWITCHED_OFF[flow]
    conv.write_metric("CONNECTOR_FLOW_OFF", flow)
    return required_handoff(conv, reason, what, destination)


def gate(conv, flow: str):
    """The task gate: the transfer when the task is switched off, else None. This template has
    no ID&V: nothing it does reads or changes an existing account."""
    return switched_off(conv, flow)
