from _gen import *  # <AUTO GENERATED>
from functions import dates, urgent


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
    # After danger at the premises, the safety line is the last thing the caller hears too, so a
    # goodbye in the same turn as the flag never replaces it.
    rep = urgent.report(conv)
    line = urgent.safety_line(conv, rep) if rep else ""
    return {"utterance": f"{line} {goodbye}".strip(), "hangup": True}
