from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""One transfer tool. When to call it is prompting (rules.txt ## Human help); this just transfers.

Task tools that must hand the call over (a write that fails, a safeguarding concern, a flow
switched off) call required_handoff with their own reason and line.

Every transfer goes to the school office (config/handoffs.yaml). When the office is closed
(opening hours known), the caller hears when we're open and is offered a message instead; a
safeguarding concern and a tool that can't finish still transfer.
"""

from functions import connector_flows, dates, hours

DESTINATION = "OFFICE"  # config/handoffs.yaml
MOCK_ENVS_EXCLUDED = ("pre-release", "pre_release", "live")
# Transfers that go through out of hours too: a safeguarding concern, and a tool that can't
# finish and must hand over.
ALWAYS_TRANSFER = ("API_ERROR", "IDNV_API_ERROR", "SAFEGUARDING")

DEFAULT_UTTERANCE = "Sure, I'll put you through to the office. One moment, please."

NO_NUMBER = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, then offer to take a message for the office team (call start_message "
    "if they want one). Never promise a callback, and keep helping with anything else."
)
NO_NUMBER_NO_MESSAGE = (
    "No transfer happened: there is no one to connect the caller to on this call. Say you can't "
    "connect them on this call, and keep helping with anything else."
)


def no_number_reply(conv) -> str:
    """NO_NUMBER, without the offer of a message while one is being taken or messages are
    switched off."""
    if conv.current_flow == "take_message" or not connector_flows.flow_enabled(
        conv, "take_message"
    ):
        return NO_NUMBER_NO_MESSAGE
    return NO_NUMBER


def open_now(conv) -> bool:
    return hours.is_open_at(conv, dates.now(conv))


def closed_reply(conv) -> str:
    """What to say instead of a transfer when the office is closed."""
    hours_line = hours.say_open_now(conv, dates.now(conv))
    offer = (
        " Offer to take a message for the office team (call start_message if they want one, unless "
        "you're taking one now)."
        if connector_flows.flow_enabled(conv, "take_message")
        else ""
    )
    return (
        "The office is closed right now, so you can't put the caller through. Tell them "
        f"that{': ' + hours_line if hours_line else '.'}{offer} Never promise a callback. "
        'Then ask: "Is there anything else I can help with in the meantime?"'
    )


def _no_number(conv, destination: str) -> bool:
    """True when the handoff config is known and has no number for this queue."""
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return False
    sip = getattr(handoffs.get(destination), "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return not number or number.upper() in {"N/A", "NA", "-"}


def required_handoff(
    conv: Conversation, handoff_reason: str, handoff_utterance: str = ""
):
    """Transfer to the office. Task tools call this directly when a task has to go to the
    team."""
    reason = (handoff_reason or "").strip().upper() or "UNSPECIFIED"
    utterance = (handoff_utterance or "").strip() or DEFAULT_UTTERANCE
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)

    if not open_now(conv) and reason not in ALWAYS_TRANSFER:
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        if conv.current_flow:
            conv.exit_flow()
        return closed_reply(conv)

    if _no_number(conv, DESTINATION):
        conv.log.warning(
            "No transfer number configured", handoff_to=DESTINATION, reason=reason
        )
        return no_number_reply(conv)
    conv.write_metric("HANDOFF_TO", DESTINATION)
    if (conv.env or "").lower() not in MOCK_ENVS_EXCLUDED:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=DESTINATION)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=DESTINATION, reason=reason, utterance=utterance
    )


@func_description(
    "Transfer the caller to the school office. When to call it is set out in the human help rules. It knows whether the office is open."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise the reason code your instructions give, e.g. "COMPLAINT".',
)
def handoff(conv: Conversation, reason: str):
    key = str(reason or "").strip().upper() or "SPEAK_TO_HUMAN"
    return required_handoff(conv, key, DEFAULT_UTTERANCE)
