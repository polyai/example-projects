from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""Transfers to the front desk: the one public handoff tool, and required_handoff for task tools.

When to transfer is prompting (rules.txt ## Human help); this module only routes. Every transfer
goes to the front desk (config/handoffs.yaml). When the front desk isn't staffed (from
`opening_hours`; blank hours are always staffed) the caller is offered a message instead, unless
the reason is one that must go through.
"""

from functions import connector_flows, dates, hours

DESTINATION = "front_desk"  # config/handoffs.yaml
LIVE_ENVS = ("pre-release", "pre_release", "live")
# Transfers that go through when the front desk isn't staffed: a tool that can't finish.
ALWAYS_TRANSFER = ("API_ERROR",)

DEFAULT_UTTERANCE = (
    "Of course. I'll put you through to the front desk now. One moment, please."
)

# Lines held in code for the reasons the rules and tools use.
REASON_LINES = {
    "SPEAK_TO_HUMAN": DEFAULT_UTTERANCE,
    "COMPLAINT": (
        "I'm really sorry to hear that. I'll put you through to the front desk so they can help. "
        "One moment, please."
    ),
    "BOOKING": (
        "Of course. I'll put you through to the front desk to book it. One moment, please."
    ),
    "LANGUAGE": "",  # the rules pass a line in the caller's language
}

NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Tell them you "
    "can't connect them on this call and keep helping."
)


def front_desk_open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def closed_reply(conv) -> str:
    """What to say instead of a transfer when the front desk isn't staffed."""
    hours_line = hours.say_open_now(conv, dates.now(conv))
    told = f"Tell them that{': ' + hours_line if hours_line else '.'}"
    if connector_flows.flow_enabled(conv, "take_message"):
        offer = (
            " Offer to take a message for the front desk (call start_message if they want one). "
            "Never promise a callback."
        )
    else:
        offer = " Never promise a callback."
    return (
        f"The front desk isn't staffed right now, so you can't put the caller through. {told}{offer} "
        'Then ask: "Is there anything else I can help with in the meantime?"'
    )


def transfer_configured(conv) -> bool:
    """A front desk number is set (blank or N/A in config/handoffs.yaml: no transfer)."""
    handoffs = conv.handoffs
    if not isinstance(handoffs, dict):
        return True  # Nothing to check against: let the platform decide.
    queue = handoffs.get(DESTINATION)
    if queue is None:
        return False
    sip = getattr(queue, "sip_config", None)
    if isinstance(sip, dict) and "phone_number" in sip:
        return str(sip.get("phone_number") or "").strip().upper() not in ("", "N/A")
    return True


def _route(conv: Conversation, reason: str, utterance: str):
    reason = (reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    utterance = (
        REASON_LINES.get(reason) or (utterance or "").strip() or DEFAULT_UTTERANCE
    )
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)

    if not front_desk_open_now(conv) and reason not in ALWAYS_TRANSFER:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        if conv.current_flow:
            conv.exit_flow()
        return closed_reply(conv)

    if not transfer_configured(conv):
        conv.log.warning("No transfer number configured", handoff_reason=reason)
        return {"content": NO_NUMBER}

    conv.write_metric("HANDOFF_TO", DESTINATION)
    if (conv.env or "").lower() not in LIVE_ENVS:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=DESTINATION)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=DESTINATION, reason=reason, utterance=utterance
    )


def required_handoff(conv: Conversation, reason: str, utterance: str):
    """A transfer a task tool makes itself (ID&V failed, a system error, a flow switched off).
    Same routing as the public tool."""
    return _route(conv, reason, utterance)


@func_description(
    "Put the caller through to the front desk. When to call it is set out in the rules (## Human help). It checks whether the front desk is staffed and says its own line."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise the reason code the rules or topic give, e.g. "COMPLAINT", "LANGUAGE".',
)
@func_parameter(
    "utterance",
    "Only for a line the rules tell you to pass (a caller speaking another language); otherwise empty: the tool says its own line.",
)
def handoff(conv: Conversation, reason: str, utterance: str):
    return _route(conv, reason, utterance)
