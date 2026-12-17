from _gen import *  # <AUTO GENERATED>
from functions import card_safety, confirm, dates


@func_description(
    "The caller has nothing else: end the call. Call it when they say no to 'anything else?' or say goodbye."
)
@func_parameter(
    "card_offered",
    "'true' if the caller offered a card or read any card digits in their latest reply. Otherwise 'false'.",
)
def end_call(conv: Conversation, card_offered: str):
    name = dates.attr(conv, "site_name")
    thanks = f"Thanks for calling {name}." if name else "Thanks for calling."
    # A card offered in the goodbye reply itself gets the card line first; one refused earlier
    # isn't said again.
    said = confirm.is_true(card_offered)
    if said:
        conv.write_metric("CARD_OFFERED", write_once=True)
    safety = card_safety.LINE if said else ""
    return {"utterance": f"{safety} {thanks} Goodbye.".strip(), "hangup": True}
