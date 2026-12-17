from _gen import *  # <AUTO GENERATED>
from functions import dates, safety


@func_description(
    "The caller has nothing else: end the call. Call it when they say no to 'anything else?' or say goodbye."
)
def end_call(conv: Conversation):
    name = dates.attr(conv, "site_name")
    goodbye = (
        f"Thanks for calling {name}. Goodbye."
        if name
        else "Thanks for calling. Goodbye."
    )
    # The safety step given on this call is said again first, so a goodbye never replaces it.
    lead = safety.goodbye_lead(conv)
    return {"utterance": f"{lead} {goodbye}" if lead else goodbye, "hangup": True}
