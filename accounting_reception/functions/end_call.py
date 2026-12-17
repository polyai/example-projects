from _gen import *  # <AUTO GENERATED>
from functions import dates


@func_description(
    "The caller has nothing else: end the call. Call it when they say no to 'anything else?' or say goodbye."
)
def end_call(conv: Conversation):
    name = dates.attr(conv, "site_name")
    goodbye = (
        f"Thank you for calling {name}. Goodbye."
        if name
        else "Thank you for calling. Goodbye."
    )
    return {"utterance": goodbye, "hangup": True}
