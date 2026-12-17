from _gen import *  # <AUTO GENERATED>
from functions import quotes


@func_description(
    "Save what the caller said about the quote: the kind of insurance, what prompted it, their state, when their current policy renews. Call it whenever they give or change any of these."
)
@func_parameter(
    "line",
    "One of: auto, home, renters, life, business, other. Empty if not given or unchanged.",
)
@func_parameter(
    "need",
    "What prompted the call or what the cover is for, in the caller's words. 'not given' if they didn't say when asked. Empty if not asked or unchanged.",
)
@func_parameter(
    "state",
    "The US state they live in, as they said it. Empty if not given or unchanged.",
)
@func_parameter(
    "renewal",
    "When their current policy renews, in the caller's words for the licensed agent (e.g. 'March', 'next month'). Exactly 'none' if they have no current policy. Empty if not given or unchanged.",
)
def update_quote(
    conv: Conversation, flow: Flow, line: str, need: str, state: str, renewal: str
):
    req = quotes.request(conv)
    if req["booked"] or req["transferred"]:
        return "This quote request is already done. Ask if there's anything else."
    before = req["line"]
    quotes.take_quote(conv, req, line, need, state, renewal)
    if req["line"] != before:
        req["offer"] = None
    return quotes.offer_next(conv, req)
