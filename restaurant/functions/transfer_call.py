from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call transfer_call in code.
# It refers the call to the variant's transfer_number_STANDARD (or the large-party number) after a
# line in the caller's language, and deflects when the restaurant is closed or has no
# number; reasons use the RESTAURANT destination and the default call message instead. To switch
# to code handoffs, reference {{fn:transfer_call}} in rules.txt (the person-request and
# misunderstanding lines) and set the reasons it replaces to not offered on calls, so the agent
# doesn't get two ways to transfer.
from functions.config_utils import (
    get_large_party_custom_phone_number,
    get_transfer_number,
)
from functions.connector_flows import flow_enabled
from functions.handoff_utterances import (
    HANDOFF_PROMPTS as HANDOFF_PROMPTS,
)
from functions.handoff_utterances import (
    get_closed_line,
    get_handoff_reason_explanation,
    get_handoff_reason_line,
    get_handoff_reason_note,
    is_english,
)
from functions.utterances import get_utterance


def _fixed_transfer_line(conv, reason: str) -> str:
    """The reason and any closed note, then the transfer line."""
    lead = " ".join(
        part
        for part in (
            get_handoff_reason_line(conv, reason),
            get_closed_line(conv, transfer_disabled=False),
        )
        if part
    )
    line = get_utterance(conv, "HANDOFF_TRANSFER")
    return f"{lead} {line}" if lead else line


def _generate_handoff_utterance(conv, reason: str = ""):
    """What the caller hears before a transfer: a fixed line, so the transfer starts at once.

    The reasons and the closed note are only written in English. On a call in another language
    an LLM words them; with neither to say, or when the wording fails, the line is fixed too.
    """
    handoff_prompt = conv.state.get("contextual_handoff_utterance")
    language = conv.state.get("language_to_speak") or "English"
    reason_note = get_handoff_reason_note(conv, reason) if reason else ""
    if (
        is_english(conv)
        or not handoff_prompt
        or not (reason_note or conv.state.get("staff_unavailable"))
    ):
        return _fixed_transfer_line(conv, reason)
    try:
        utterance = conv.utils.prompt_llm(
            prompt=f"Generate a handoff message for a caller. Instructions: {handoff_prompt}{reason_note} Say it in one short sentence, in {language}. Output ONLY the message, nothing else.",
            show_history=True,
            return_json=False,
        )
    except Exception as e:
        conv.log.error(
            "Handoff utterance generation failed",
            reason=reason,
            error_type=type(e).__name__,
        )
        # The text can quote the conversation: Studio only.
        conv.log.error(
            "Handoff utterance generation failed: details", error=str(e), is_pii=True
        )
        utterance = None
    if (
        isinstance(utterance, str)
        and utterance.strip()
        and len(utterance.strip()) <= 4096
    ):
        return utterance.strip()
    return _fixed_transfer_line(conv, reason)


# Reasons where the caller must also hear that their request did not go through.
# The model words it from this guidance, so these results carry no fixed line.
_UNAVAILABLE_CONTENT = {
    "large_party_submission_failed": (
        " The event inquiry was not sent and cannot be sent on this call. Tell the caller, "
        "in your own words and in one short reply, that their event inquiry could not be sent "
        "and that they can try again later; then ask if there's anything else. Don't mention "
        "transferring or connecting them. Never offer to submit it again or say you are trying "
        "again."
    )
}

# Follows every deflection. Given only the line, the agent offered the transfer it had just
# been refused, then a message it could not take. No transfer verbs outside "Don't mention".
DEFLECTED_HANDOFF_NOTE = (
    "Nobody can take this call right now and nothing has been passed on to anyone. Say that "
    "once. Don't mention transferring or putting them through, don't offer to have someone call "
    "them back, and carry on helping with anything else."
)
# With take_message on, a message for the manager is what the human-help rules send a failed
# transfer to.
_MESSAGES_TAKEN = (
    " If they want the manager to hear about it, you may offer to take a message with "
    "start_message. Never say a message was passed on unless a tool just did."
)
# Switched off, start_message would only come back here.
_MESSAGES_NOT_TAKEN = (
    " Don't offer to take a message. Messages for the manager aren't taken on this line "
    "either: don't offer one or call start_message."
)


def deflected_handoff_note(conv) -> str:
    """The instruction that follows a deflection: whether a message may be offered depends on
    the take_message switch."""
    messages = (
        _MESSAGES_TAKEN if flow_enabled(conv, "take_message") else _MESSAGES_NOT_TAKEN
    )
    return DEFLECTED_HANDOFF_NOTE + messages


def deflect_handoff(conv, reason: str):
    """No one to connect to: say so once, the same way if asked again, and keep helping."""
    if conv.state.get("transfer_disabled"):
        conv.write_metric("OOH_DEFLECTED_HANDOFF_REASON", reason)
    else:
        # In hours, but no number is configured: never refer the call to a placeholder.
        conv.log.warning(
            "No transfer number configured; deflecting handoff", reason=reason
        )
    if conv.current_flow:
        conv.exit_flow()
    note = deflected_handoff_note(conv)
    constraint = get_handoff_reason_explanation(conv, reason)
    reason_for_agent = f" Reason for the transfer: {constraint}." if constraint else ""
    if reason in _UNAVAILABLE_CONTENT:
        return {
            "content": "No transfer happened: there is no one to connect the caller to on this "
            f"call.{reason_for_agent}{_UNAVAILABLE_CONTENT[reason]}\n\n{note}",
        }
    reason_line = get_handoff_reason_line(conv, reason)
    # Already told for this reason: the same line again, as a second, differently worded answer
    # reads as news to the caller. Kept per reason, as the line is spoken as it is: a later
    # deflection for another reason says its own reason, not the first one's.
    lines = conv.state.get("handoff_deflected_by_reason") or {}
    line = lines.get(reason)
    if not line:
        line = " ".join(
            part
            for part in (
                reason_line,
                get_closed_line(conv, transfer_disabled=True),
                get_utterance(conv, "HANDOFF_UNAVAILABLE"),
            )
            if part
        )
        conv.state.handoff_deflected_by_reason = {**lines, reason: line}
    conv.state.handoff_deflected = line
    # Spoken with end_turn: as data, the agent called the transfer again until its turn ran out
    # of steps. A tool that passes the result on as data gives the agent the line to say.
    return {
        "utterance": line,
        "content": f"{line}\n\n{note}{'' if reason_line else reason_for_agent}",
        "end_turn": True,
    }


def _destination(conv, handoff_to):
    if handoff_to == "LARGE_PARTY_CUSTOM":
        number = get_large_party_custom_phone_number(conv)
    else:
        number = get_transfer_number(conv, "STANDARD")
    return (
        number
        if number and str(number).strip().upper() not in {"N/A", "NA", "-"}
        else None
    )


def _emit_transfer(conv, reason, handoff_to="STANDARD"):
    """Refer the call to the destination's number, or deflect when nobody can take it."""
    if reason == "restaurant_max_group_size":
        party_size = conv.state.get("requested_party_size")
        if party_size is not None:
            conv.write_metric("LARGE_PARTY_COVERS", int(party_size))
    number = _destination(conv, handoff_to)
    if conv.state.get("transfer_disabled") or not number:
        return deflect_handoff(conv, reason)
    return {
        "utterance": _generate_handoff_utterance(conv, reason),
        "handoff": {
            "type": handoff_to,
            "reason": reason,
            "refer": {"phone_number": number},
        },
    }


def _transfer_required(conv, reason):
    """Transfer chosen by a task tool (party too large, staff must make the change, API down)."""
    return _emit_transfer(conv, reason)


@func_description(
    "Transfer the caller to the restaurant team. When to call it is set out in the human help rules."
)
@func_parameter(
    "reason",
    'Short snake_case reason. Use "speak_to_human" when the caller asked for a person, otherwise what the caller needs, e.g. "complaint", "ood_loop", "booked_online", or "update_booking_requires_host" (a booking change you cannot make: name, email, phone number or experience).',
)
def transfer_call(conv: Conversation, reason: str):
    return _emit_transfer(
        conv, (reason or "speak_to_human").strip() or "speak_to_human"
    )
