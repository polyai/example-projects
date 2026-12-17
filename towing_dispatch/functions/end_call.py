from _gen import *  # <AUTO GENERATED>
from functions import dates, safety


@func_description(
    "The caller has nothing else: end the call. Call it only when they say no to 'anything else?' or say goodbye, and ask nothing in that reply. If their reply has a question or a yes, answer it instead and don't call this."
)
def end_call(conv: Conversation):
    name = dates.attr(conv, "site_name")
    goodbye = (
        f"Thanks for calling {name}. Goodbye."
        if name
        else "Thanks for calling. Goodbye."
    )
    # A safety step raised on this call is repeated, so a goodbye in the same turn as the
    # safety line never replaces it.
    reminder = safety.reminder(conv)
    return {
        "utterance": f"{reminder} {goodbye}" if reminder else goodbye,
        "hangup": True,
    }
