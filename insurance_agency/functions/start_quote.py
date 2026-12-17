from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, quotes


@func_description(
    "The caller wants a new insurance quote, or to buy or add cover (a new car, a new home, switching insurer). Call it as soon as they say so. Not for a claim, or for a question about a quote they already have (start_message, topic 'quote_follow_up'), or to be contacted later about a renewal (start_follow_up)."
)
@func_parameter(
    "line",
    "The kind of insurance: one of auto, home, renters, life, business, other. Empty if they haven't said.",
)
@func_parameter(
    "need",
    "What prompted the call or what the cover is for, briefly, in the caller's words (e.g. 'just bought a car', 'renewal price went up'). Empty if they haven't said.",
)
def start_quote(conv: Conversation, line: str, need: str):
    conv.write_metric("PRIMARY_INTENT", "QUOTE_REQUEST")
    off = connector_flows.gate(conv, "quote_request")
    if off:
        return off
    req = quotes.request(conv)
    if conv.current_flow != "quote_request" or req["booked"] or req["transferred"]:
        req = quotes.new_request()
    quotes.take_quote(conv, req, line, need, "", "")
    conv.goto_flow("quote_request")
    conv.write_metric("QUOTE_FLOW_INITIATED", write_once=True)
    return quotes.offer_next(conv, req)
