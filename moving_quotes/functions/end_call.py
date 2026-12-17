from _gen import *  # <AUTO GENERATED>
from functions import dates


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
    # A safety step given on this call is said again first, so a goodbye in the same turn as the
    # safety step never replaces it.
    safety_repeat = str(conv.state.safety_repeat or "").strip()
    if safety_repeat:
        goodbye = f"{safety_repeat} {goodbye}"
    return {"utterance": goodbye, "hangup": True}
