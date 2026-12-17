from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code.
# Its opening-hours and transfer checks only apply when it is used. To switch to code handoffs,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""One transfer tool, `handoff`, the "call us" line, and the fallbacks tools use when they can't
finish.

When to call `handoff` is prompting (rules.txt ## Human help); this just transfers, or says why
it can't. Transfers go through once config/handoffs.yaml has somewhere to send the call:
`front_desk` with a real number, or another handoff with one (renamed, or a new default). With
none, a caller who asks for a person is offered a message or a consultation instead, whichever
flows are on. Otherwise a transfer goes through while the office is open by the variant's hours
(functions/hours.py); out of hours the caller hears when it opens. Unknown hours count as open.

Once handoff reasons are on, a caller's request for a person goes through the platform's
reason tool instead; this module stays the path for code handoffs (`cant_finish`,
`required_handoff`).

Task tools call `required_handoff` (a task switched off in functions/connector_flows.py) or
`cant_finish` (a number they couldn't take after the last attempt, a system error). Urgent
matters never transfer: they are flagged (flows/urgent_matter) after the safety line.
"""

from functions import connector_flows, dates, hours

DESTINATION = "front_desk"  # config/handoffs.yaml
DEFAULT_HANDOFF_UTTERANCE = (
    "Sure, I'll put you through to the front desk. One moment, please."
)
LIVE_ENVS = ("pre-release", "pre_release", "live")
# What the agent can offer instead when no one can take the call, by the flow each starts.
OFFERS = (
    ("take_message", "take a message (start_message)"),
    ("book_consultation", "book a consultation (start_consultation)"),
)


def _offer(lines) -> str:
    return f"offer to {' or '.join(lines)}" if lines else ""


def offer(conv) -> str:
    """What to offer when no one can take the call: only the flows switched on
    (functions/connector_flows.py). "" when they're all off."""
    on = {
        "take_message": connector_flows.flow_enabled(conv, "take_message"),
        "book_consultation": connector_flows.flow_enabled(conv, "book_consultation"),
    }
    return _offer([line for flow, line in OFFERS if on[flow]])


def _not_connected(instead: str) -> str:
    if not instead:
        return (
            "NOT CONNECTED: no one can be put through on this line. Say you can't connect them "
            "to a person on this call, and keep helping with anything else. Never say anyone was "
            "paged or will call back."
        )
    return (
        "NOT CONNECTED: no one can be put through on this line. Say you can't connect them to a "
        f"person right now, and {instead}. Never say anyone was paged or will call back. If they "
        "decline, don't offer again unless they ask."
    )


NOT_CONNECTED = _not_connected(_offer([line for _, line in OFFERS]))  # every flow on


def _number(h) -> str:
    sip = getattr(h, "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return "" if number.upper() in {"N/A", "NA", "-"} else number


def destination(conv) -> str | None:
    """The handoff in config/handoffs.yaml to put the caller through to: `front_desk` when it has a
    number, else the first other one with a number (a renamed or newly added default). The
    runtime doesn't say which is the default, so config order decides.
    None when nothing can take the call; unknown handoff config counts as `front_desk`."""
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return DESTINATION
    wanted = handoffs.get(DESTINATION)
    if wanted is not None and _number(wanted):
        return DESTINATION
    return next((name for name, h in handoffs.items() if _number(h)), None)


def transfers_enabled(conv) -> bool:
    """There is a handoff that can take the call."""
    return destination(conv) is not None


def open_now(conv) -> bool:
    """Open at this moment by the variant's hours. Unknown hours count as open."""
    return hours.is_open_at(conv, dates.now(conv))


def call_us_line(conv) -> str:
    """'please call (555) 010-0100 when the office opens at 8:30am on Monday'. No time is said
    when the hours aren't known, and no number when it's blank."""
    phone = dates.attr(conv, "phone_number")
    call = f"please call {phone}" if phone else "please call the office"
    if not hours.known(conv):
        return f"{call} during office hours"
    reopens = hours.opens_again(conv, dates.now(conv))
    return f"{call} when the office opens {reopens}" if reopens else call


def office_status(conv) -> str:
    """'The office is closed right now; it opens again at 8:30am on Monday.' "" when unknown."""
    return hours.say_open_now(conv, dates.now(conv))


def _put_through(conv, reason: str, utterance: str):
    to = destination(conv)
    conv.write_metric("HANDOFF_TO", to)
    if (conv.env or "").lower() not in LIVE_ENVS:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=to)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(destination=to, reason=reason, utterance=utterance)


def _reason(reason) -> str:
    return str(reason or "").strip().upper() or "SPEAK_TO_HUMAN"


def transfer(conv, reason: str, utterance: str = ""):
    """Put the caller through to the front desk, or say why not: no number, or closed."""
    reason = _reason(reason)
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if not transfers_enabled(conv):
        return _not_connected(offer(conv))
    if not open_now(conv):
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        instead = offer(conv)
        then = f" Then {instead}." if instead else ""
        return (
            f'OFFICE CLOSED: no one can be put through. Say: "{office_status(conv)}"{then} Never '
            "promise a callback. "
            'Then ask: "Is there anything else I can help with in the meantime?"'
        )
    return _put_through(conv, reason, utterance or DEFAULT_HANDOFF_UTTERANCE)


def cant_finish(conv, reason: str, what: str):
    """The last attempt failed: put the caller through if there's a number and the office is
    open, otherwise tell them to call the office, and stop the task."""
    if transfers_enabled(conv) and open_now(conv):
        return transfer(
            conv,
            reason,
            f"Sorry, {what}. Let me put you through to the front desk. One moment.",
        )
    reason = _reason(reason)
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if conv.current_flow:
        conv.exit_flow()
    return (
        f'STOPPED: {what}. Say: "I\'m sorry, {what}. To finish this, {call_us_line(conv)}." '
        'Then ask: "Is there anything else I can help with in the meantime?" Never promise a '
        "callback."
    )


def required_handoff(conv, reason: str, what: str):
    """A task this line can't do (switched off): the transfer, or how to reach the office."""
    return cant_finish(conv, reason, what)


@func_description(
    "Put the caller through to the front desk. When to call it is set out in the human help rules. It says if no one can take the call, and what to offer instead."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise a short reason code, e.g. "BILLING".',
)
def handoff(conv: Conversation, reason: str):
    conv.write_metric("PRIMARY_INTENT", "SPEAK_TO_PERSON")
    return transfer(conv, reason, DEFAULT_HANDOFF_UTTERANCE)
