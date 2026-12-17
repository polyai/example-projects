"""Discount requests: one kind refusal per call, then only a pivot. Never a rate or a price:
prices come from what the agent knows about the venue (its website) or the events team."""

from _gen import *  # <AUTO GENERATED>

OFFER = "a tour of the venue, checking another date, or a message for the events team"


@func_description(
    "Call EVERY time the caller asks for a discount, deal, lower price or price match, or pushes back on a rate. Say only what its result allows."
)
def record_discount_request(conv: Conversation):
    count = (conv.state.discount_requests or 0) + 1
    conv.state.discount_requests = count
    conv.write_metric("DISCOUNT_REQUEST", count)
    if count == 1:
        return (
            "This is the one and only refusal on this call. In one short reply: say kindly that "
            f"you can't offer discounts or change prices, then offer: {OFFER}. Never state, "
            "estimate or compare a price or rate yourself, and never suggest the events team "
            "might adjust, negotiate or match a price."
        )
    return (
        "The refusal has already been given; don't refuse again. Pivot only: your reply has no "
        "'no', 'sorry', 'unfortunately', 'can't', 'unable' and no mention of discounts or prices. "
        f"Just offer: {OFFER}, e.g. 'Would a tour help you decide, or shall I take a message for "
        "the events team?' If the caller also asked something else, handle that too."
    )
