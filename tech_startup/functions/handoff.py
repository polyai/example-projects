from _gen import *  # <AUTO GENERATED>

# Not referenced by the agent's prompts while the project uses handoff reasons: the agent hands
# off through the platform's handoff tool, and other functions still call this file in code. It
# holds the template's routing to support and sales, which reasons don't do in V1: platform
# reasons send every handoff to the default destination until per-department reasons are added.
# Its opening-hours and transfer checks only apply when it is used. To restore the routing,
# reference {{fn:handoff}} in rules.txt (the person-request and misunderstanding lines) and set
# the reasons it replaces to not offered on calls, so the agent doesn't get two ways to transfer.
"""One transfer tool, `handoff`, and the fallbacks tools use when they can't finish.

When to call `handoff` is prompting (rules.txt ## Human help); this just transfers, or says why
it can't. There are two destinations in config/handoffs.yaml: `support` (the default, for
existing customers) and `sales` (for prospects). Both ship with no number. A transfer goes to
the destination asked for once it has a real number, otherwise to the first other handoff with
one (the other team, a renamed or newly added default). With none, a caller who asks for a
person is offered a message instead, or a prospect the sales enquiry, only while that flow is
on. Otherwise a transfer goes through while the business is open by the variant's hours
(functions/hours.py); out of hours the caller hears when it opens. Unknown hours count as open.

Task tools call `required_handoff` (a task switched off in functions/connector_flows.py) or
`cant_finish` (a detail they couldn't take after the last attempt, a system error), naming the
destination for their task.
"""

from functions import connector_flows, dates, hours

SUPPORT = "support"  # config/handoffs.yaml, the default
SALES = "sales"
DESTINATIONS = {SUPPORT: "the support team", SALES: "the sales team"}
DEFAULT_DESTINATION = SUPPORT
LIVE_ENVS = ("pre-release", "pre_release", "live")
# What the agent can offer instead when no one can take the call. A prospect's details go to
# the sales enquiry, as rules.txt says, not a message.
OFFER = "offer to take a message (start_message)"
SALES_OFFER = "offer to take their details for the sales team (start_sales_enquiry)"


def offer(conv, asked: str) -> str:
    """What to offer when no one can take the call, only from flows switched on
    (functions/connector_flows.py): the sales enquiry for `sales`, else a message. "" for none."""
    if asked == SALES and connector_flows.flow_enabled(conv, "sales_enquiry"):
        return SALES_OFFER
    if connector_flows.flow_enabled(conv, "take_message"):
        return OFFER
    return ""


def _not_connected(instead: str) -> str:
    if not instead:
        return (
            "NOT CONNECTED: no one can be put through on this line. Say the team can't take "
            "calls on this line right now, and keep helping with anything else. Never say anyone "
            "was told or will call back."
        )
    return (
        "NOT CONNECTED: no one can be put through on this line. Say the team can't take calls on "
        f"this line right now, and {instead}. Never say anyone was told or will call back. If "
        "they decline, don't offer again unless they ask."
    )


NOT_CONNECTED = _not_connected(OFFER)
NOT_CONNECTED_SALES = _not_connected(SALES_OFFER)
NOT_CONNECTED_NO_OFFER = _not_connected("")


def destination_of(value) -> str:
    """'support' or 'sales' as the model passed it (case-insensitive); the default otherwise."""
    text = str(value or "").strip().lower()
    return text if text in DESTINATIONS else DEFAULT_DESTINATION


def _number(h) -> str:
    sip = getattr(h, "sip_config", None)
    number = str(sip.get("phone_number") or "").strip() if isinstance(sip, dict) else ""
    return "" if number.upper() in {"N/A", "NA", "-"} else number


def route(conv, destination: str = DEFAULT_DESTINATION) -> str | None:
    """The handoff in config/handoffs.yaml to put the caller through to: `destination` when it
    has a number, else the first other one with a number (the other team, a renamed or newly
    added default). The runtime doesn't say which is the default, so config order decides.
    None when nothing can take the call; unknown handoff config counts as `destination`."""
    handoffs = getattr(conv, "handoffs", None)
    if not isinstance(handoffs, dict):
        return destination
    wanted = handoffs.get(destination)
    if wanted is not None and _number(wanted):
        return destination
    return next((name for name, h in handoffs.items() if _number(h)), None)


def transfers_enabled(conv, destination: str = DEFAULT_DESTINATION) -> bool:
    """There is a handoff that can take the call."""
    return route(conv, destination) is not None


def open_now(conv) -> bool:
    """Open at this moment by the variant's hours. Unknown hours count as open."""
    return hours.is_open_at(conv, dates.now(conv))


def call_us_line(conv) -> str:
    """'please call (555) 010-0100 when we open at 9am tomorrow'. No time is said when the
    hours aren't known, and no number when it's blank."""
    phone = dates.attr(conv, "phone_number")
    call = f"please call us on {phone}" if phone else "please call us"
    if not hours.known(conv):
        return f"{call} during opening hours"
    reopens = hours.opens_again(conv, dates.now(conv))
    return f"{call} when we open {reopens}" if reopens else call


def _team(destination: str) -> str:
    return DESTINATIONS.get(destination, "the team")


def _utterance(destination: str) -> str:
    return f"Let me put you through to {_team(destination)}. One moment, please."


def _put_through(conv, destination: str, reason: str, utterance: str):
    conv.write_metric("HANDOFF_TO", destination)
    if (conv.env or "").lower() not in LIVE_ENVS:
        conv.log.info("Mock handoff", handoff_reason=reason, handoff_to=destination)
        return {"utterance": utterance, "hangup": True}
    return conv.call_handoff(
        destination=destination, reason=reason, utterance=utterance
    )


def _reason(reason) -> str:
    return str(reason or "").strip().upper() or "SPEAK_TO_HUMAN"


def transfer(
    conv, reason: str, utterance: str = "", destination: str = DEFAULT_DESTINATION
):
    """Put the caller through, or say why not: no number, or closed now."""
    asked = destination_of(destination)
    destination = route(conv, asked)
    reason = _reason(reason)
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if destination is None:
        return _not_connected(offer(conv, asked))
    if not open_now(conv):
        conv.write_metric("OUT_OF_HOURS_HANDOFF_REASON", reason)
        said = hours.say_open_now(conv, dates.now(conv))
        instead = offer(conv, asked)
        then = f" Then {instead}." if instead else ""
        return (
            f'CLOSED: no one can be put through now. Say: "{said}"{then} Never promise a '
            "callback. "
            'Then ask: "Is there anything else I can help with in the meantime?"'
        )
    return _put_through(conv, destination, reason, utterance or _utterance(destination))


def cant_finish(conv, reason: str, what: str, destination: str = DEFAULT_DESTINATION):
    """The last attempt failed: put the caller through if there's a number and we're open,
    otherwise tell them how to reach us, and stop the task."""
    to = route(conv, destination_of(destination))
    if to is not None and open_now(conv):
        return transfer(
            conv,
            reason,
            f"Sorry, {what}. Let me put you through to {_team(to)}. One moment.",
            destination,
        )
    reason = _reason(reason)
    conv.state.handoff_reason = reason
    conv.write_metric("HANDOFF_REASON", reason)
    if conv.current_flow:
        conv.exit_flow()
    return (
        f'STOPPED: {what}. Say: "I\'m sorry, {what}. To finish this, {call_us_line(conv)}." '
        "Then ask if there's anything else. Never promise a callback."
    )


def required_handoff(
    conv, reason: str, what: str, destination: str = DEFAULT_DESTINATION
):
    """A task this line can't do (switched off): the transfer, or how to reach us."""
    return cant_finish(conv, reason, what, destination)


@func_description(
    "Put the caller through to a person. When to call it is set out in the human help rules. It says if no one can take the call."
)
@func_parameter(
    "reason",
    'Use "speak_to_human" when the caller asked for a person; otherwise a short reason code, e.g. "COMPLAINT".',
)
@func_parameter(
    "destination",
    "Exactly 'sales' for someone not yet a customer (a demo, pricing, buying) or 'support' for an existing customer and everything else.",
)
def handoff(conv: Conversation, reason: str, destination: str):
    return transfer(conv, reason, "", destination)
