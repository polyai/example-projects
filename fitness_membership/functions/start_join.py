from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, gym, messages, sms_capability
from functions.join import (
    ask_to_send,
    join_request,
    join_state,
    next_line,
    use_calling_number,
)

SMS_TEMPLATE = "join_link"


def _join_by_message(conv, plan: str) -> str:
    """Texting is off (the default) or there's no join link: take the caller's details for the
    club team, who help them join. A join link the gym has is said, never texted."""
    off = connector_flows.switched_off(conv, "take_message")
    if off:
        return off
    wanted = (
        f"Would like to join ({gym.plan_label(plan)})" if plan else "Would like to join"
    )
    conv.state.message = {
        **messages.message_request(conv),
        "topic": "join",
        "text": wanted,
    }
    conv.state.readbacks = {
        k: v
        for k, v in (conv.state.readbacks or {}).items()
        if k != messages.READBACK_KEY
    }
    conv.goto_flow("take_message")
    url = gym.attr(conv, "join_url")
    online = f" Then say they can also join online at {url}." if url else ""
    return (
        'Say: "I can pass your details to the club team, who\'ll help you join."'
        f"{online} Never take card details. Ask for their name, unless "
        f"they've said it, then call take_message with what they give.\n\n"
        f"{messages.message_state(conv)}"
    )


@func_description(
    "The caller wants to join or sign up for a membership plan. Call it as soon as that's clear. Never take card details."
)
@func_parameter(
    "plan", "'off_peak' or 'anytime' if the caller has chosen. Empty string if not."
)
def start_join(conv: Conversation, plan: str):
    conv.write_metric("PRIMARY_INTENT", "JOIN")
    off = connector_flows.gate(conv, "join_plan", verify=False)
    if off:
        return off
    conv.state.join = None
    req = join_request(conv)
    req["plan"] = gym.parse_plan(plan)
    if not gym.attr(conv, "join_url") or not sms_capability.ready(conv, SMS_TEMPLATE):
        return _join_by_message(conv, req["plan"])
    conv.state.join = req
    # SMS templates read state variables, not variant attributes.
    conv.state.site_name = gym.attr(conv, "site_name")
    conv.state.join_url = gym.attr(conv, "join_url")
    use_calling_number(conv, req)
    conv.state.join = req
    conv.goto_flow("join_plan")
    if req["plan"] and req["phone"]:
        return ask_to_send(conv, req)
    return f"{next_line(conv, req)}\n\n{join_state(conv)}"
