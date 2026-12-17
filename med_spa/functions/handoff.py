# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to front_desk and clinical_team, which reasons don't do in V1:
# platform reasons send every handoff to the default destination until per-department reasons are
# added. Its opening-hours and transfer checks only apply when it is used. To restore the routing,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, consultations, dates, hours

DESTINATION = "front_desk"  # config/handoffs.yaml, the default
# Reasons that go to a team other than the front desk (config/handoffs.yaml).
ROUTES = {"ADVERSE_REACTION": "clinical_team"}
MOCK_ENVS_EXCLUDED = ("pre-release", "pre_release", "live")
# Transfers that go through out of hours too: a caller with a danger sign who asks for a
# person, and a tool that can't finish and must hand over.
ALWAYS_TRANSFER = ("URGENT", "API_ERROR")

DEFAULT_UTTERANCE = "Sure, I'll put you through to the front desk. One moment please."
# No number set up for the destination (config/handoffs.yaml): nobody to put the caller through to.
NO_NUMBER = (
    "NOT TRANSFERRED: there's no one to put the caller through to on this call. Say so in one "
    "sentence, offer to take a message for the team (start_message), and keep helping."
)
NO_NUMBER_NO_MESSAGE = (
    "NOT TRANSFERRED: there's no one to put the caller through to on this call. Say so in one "
    "sentence, and keep helping with anything else."
)


def spa_open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def closed_reply(conv, offer_message: bool = True) -> str:
    """What to say instead of a transfer when the spa is closed."""
    after = consultations.attr(conv, "after_hours_info")
    hours_line = hours.say_open_now(conv, dates.now(conv))
    offer = (
        "Offer to take a message for the team (call start_message if they want one). "
        if offer_message and connector_flows.flow_enabled(conv, "take_message")
        else ""
    )
    return (
        "The spa is closed right now, so you can't put the caller through. Tell them "
        f"that{': ' + hours_line if hours_line else '.'}"
        f"{' Then tell them: ' + after if after else ''} "
        f"{offer}Never promise a callback. "
        'Then ask: "Is there anything else I can help with in the meantime?"'
    )


def has_number(conv, destination: str = DESTINATION) -> bool:
    """False only when the destination's handoff is configured with no phone number."""
    queues = getattr(conv, "handoffs", None)
    if not isinstance(queues, dict) or destination not in queues:
        return True
    sip = getattr(queues[destination], "sip_config", None)
    number = sip.get("phone_number") if isinstance(sip, dict) else None
    return str(number or "").strip().upper() not in ("", "N/A")


def transfer(conv, reason: str, utterance: str = "", offer_message: bool = True):
    """The transfer every tool makes. Out of hours (except ALWAYS_TRANSFER) the closed reply;
    with no number configured, NO_NUMBER; on mock environments a spoken line and a hang-up.
    A message is offered only while the take_message flow is on."""
    reason = (reason or "").strip().upper() or "UNSPECIFIED"
    utterance = (utterance or "").strip() or DEFAULT_UTTERANCE
    destination = ROUTES.get(reason, DESTINATION)
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)

    if not spa_open_now(conv) and reason not in ALWAYS_TRANSFER:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        if conv.current_flow:
            conv.exit_flow()
        return closed_reply(conv, offer_message)
    if not has_number(conv, destination):
        conv.write_metric("HANDOFF_NO_NUMBER", reason)
        if conv.current_flow:
            conv.exit_flow()
        if offer_message and connector_flows.flow_enabled(conv, "take_message"):
            return NO_NUMBER
        return NO_NUMBER_NO_MESSAGE

    conv.write_metric("HANDOFF_TO", destination)
    if (conv.env or "").lower() not in MOCK_ENVS_EXCLUDED:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=destination)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=destination, reason=reason, utterance=utterance
    )


@func_description(
    "Put the caller through to the front desk, or to the clinical team for a reaction after a treatment. Call it whenever you tell the caller you're putting them through, in the same turn. It checks whether the spa is open."
)
@func_parameter(
    "handoff_reason",
    "The reason code from your instructions, e.g. SPEAK_TO, ADVERSE_REACTION or URGENT. Copy it exactly.",
)
@func_parameter(
    "handoff_utterance",
    'What to say before transferring. Empty string to use "Sure, I\'ll put you through to the front desk. One moment please."',
)
def handoff(conv: Conversation, handoff_reason: str, handoff_utterance: str):
    return transfer(conv, handoff_reason, handoff_utterance)
