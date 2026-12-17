from _gen import *  # <AUTO GENERATED>
from functions import appointments


@func_description(
    "The caller has nothing else: end the call. Call it when they say no to 'anything else?' or say goodbye."
)
def end_call(conv: Conversation):
    name = appointments.attr(conv, "site_name")
    goodbye = (
        f"Thanks for calling {name}. Goodbye."
        if name
        else "Thanks for calling. Goodbye."
    )
    return {"utterance": goodbye, "hangup": True}
