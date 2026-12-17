from _gen import *  # <AUTO GENERATED>
from flows.freeze_card.functions.freeze_card import change
from functions import cards


@func_description(
    "Unfreeze the frozen card you read back, once the caller has agreed to the readback question. Called first, or after a change of card, it unfreezes nothing and returns the readback."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure' or 'sounds good' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, unfreezing that now.", 3), ("Just a moment.", 3)],
)
def unfreeze_card(conv: Conversation, flow: Flow, caller_confirmed: str):
    if not cards.verified(conv):
        return cards.gate(conv, "freeze_card")
    return change(conv, "unfreeze", caller_confirmed)
