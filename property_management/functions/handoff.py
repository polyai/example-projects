from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to OFFICE, LEASING and ON_CALL, which reasons don't do in V1:
# platform reasons send every handoff to the default destination until per-department reasons are
# added. Its opening-hours and transfer checks only apply when it is used. To restore the routing,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""Transfers to the management office, the leasing team and the on-call maintenance team.

One model-callable tool, `handoff`, with a reason; `agent_settings/rules.txt` `## Human help`
says when to use it. Task tools call `required_handoff` for their own transfers (an emergency, a
check that failed, a number they couldn't take, a system error, a switched-off flow).

Where it goes (config/handoffs.yaml): emergencies to ON_CALL, prospects' reasons (tours, homes
to let, applications) to LEASING, everything else to OFFICE. Out of hours (from the
`opening_hours` attribute, functions/hours.py) a transfer doesn't go through: the caller is told
when the office opens and offered a message (while the take_message flow is on). Emergencies and
system errors go through at any hour. A destination with no number configured says so and the
agent keeps helping.
"""

import re

from functions import connector_flows, dates, hours, policy

OFFICE, LEASING, ON_CALL = "OFFICE", "LEASING", "ON_CALL"
EMERGENCY_REASONS = ("EMERGENCY",)
LEASING_REASONS = ("LEASING", "TOUR", "BOOK_TOUR", "CHECK_AVAILABILITY", "APPLICATION")
MOCK_ENVS_EXCLUDED = ("pre-release", "pre_release", "live")
# Transfers that go through out of hours too.
ALWAYS_TRANSFER = ("API_ERROR", "EMERGENCY")
LINES = {
    OFFICE: "Of course, I'll put you through to the office now. One moment, please.",
    LEASING: "Of course, I'll put you through to our leasing team now. One moment, please.",
    ON_CALL: "I'm putting you through to our on-call maintenance team now. One moment, please.",
}


def destination(reason: str) -> str:
    if reason in EMERGENCY_REASONS:
        return ON_CALL
    if reason in LEASING_REASONS or reason.startswith("TOUR_"):
        return LEASING
    return OFFICE


def open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def _configured(conv, where: str) -> bool:
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return True
    sip = getattr(handoffs.get(where), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return bool(number) and number.upper() not in {"N/A", "NA", "-"}


def _closed(conv, utterance: str) -> str:
    """What the caller hears instead of a transfer when the office is closed: the tool's own
    apology, if it gave one, then the offer of a message, given word for word so the model
    doesn't promise a callback instead."""
    if conv.current_flow:
        conv.exit_flow()
    first = re.split(r"(?<=[.!?])\s", (utterance or "").strip(), maxsplit=1)[0]
    lead = f"{first} " if re.match(r"(i.m )?sorry", first, re.IGNORECASE) else ""
    if not connector_flows.flow_enabled(conv, "take_message"):
        return (
            f'NOT TRANSFERRED: the office is closed. Say: "{lead}The office is closed right now, '
            "so I can't put you through.\" If they ask when it opens, call get_opening_hours. "
            "Never promise a callback. An emergency still goes through at any hour with "
            'start_emergency. Then ask: "Is there anything else I can help with in the meantime?"'
        )
    return (
        f'NOT TRANSFERRED: the office is closed. Say: "{lead}The office is closed right now, so '
        'I can\'t put you through." Then ask: "Would you like me to take a message for them?" '
        "and wait for the answer. If they say yes, or anything but a no, call start_message now, "
        "before you reply. If they ask when it opens, call get_opening_hours. Never promise a "
        "callback. An emergency still goes through at any hour with start_emergency. After the "
        'message, or a no: "Is there anything else I can help with in the meantime?"'
    )


def no_number_reply(conv) -> str:
    """What to say when there's no office or leasing number to put the caller through to."""
    if not connector_flows.flow_enabled(conv, "take_message"):
        return (
            "No transfer happened: there's no one to connect the caller to on this call. Say "
            "so in one short sentence, then keep helping with anything else."
        )
    return (
        "No transfer happened: there's no one to connect the caller to on this call. Say "
        "so in one short sentence, then keep helping: offer to take a message "
        "(start_message)."
    )


def _route(conv, reason: str, utterance: str):
    reason = (reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if reason not in ALWAYS_TRANSFER and not open_now(conv):
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        return _closed(conv, utterance)
    where = destination(reason)
    if not _configured(conv, where):
        conv.write_metric("HANDOFF_NOT_CONFIGURED", reason)
        if where == ON_CALL:
            return {
                "content": (
                    "No transfer happened: there's no on-call number to connect them to. Say: "
                    f'"If anyone is in danger, please call {policy.emergency_number(conv)} now." '
                    "Then say it's flagged as urgent for the maintenance team and keep helping."
                )
            }
        return {"content": no_number_reply(conv)}
    utterance = (utterance or "").strip() or LINES[where]
    conv.write_metric("HANDOFF_TO", where)
    if (conv.env or "").lower() not in MOCK_ENVS_EXCLUDED:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=where)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(destination=where, reason=reason, utterance=utterance)


def required_handoff(conv, reason: str, utterance: str):
    """A task tool's own transfer: an emergency, or it can't finish, or its flow is off."""
    return _route(conv, reason, utterance)


@func_description(
    "Put the caller through to a person. Call it in the same turn you say you're putting them through, with the reason; the tool says the line and checks the office is open."
)
@func_parameter(
    "reason",
    "speak_to_human (they asked for a person), LEASING (a prospect's question for the leasing team), or a short reason in your words.",
)
@func_parameter(
    "utterance", "What to say as the transfer starts. Empty for the tool's own line."
)
def handoff(conv: Conversation, reason: str, utterance: str):
    return _route(conv, reason, utterance)
