from _gen import *  # <AUTO GENERATED>
from functions import dates


@func_description(
    "The caller has nothing else: end the call. Call it when they say no to 'anything else?' or say goodbye."
)
def end_call(conv: Conversation):
    name = dates.attr(conv, "site_name")
    thanks = f"Thanks for calling {name}." if name else "Thanks for calling."
    # The emergency line, if given on this call, is said once more first; nothing else is.
    line = conv.state.safety_line if isinstance(conv.state.safety_line, str) else ""
    lead = f"{line.strip()} " if line.strip() else ""
    return {"utterance": f"{lead}{thanks} Goodbye.", "hangup": True}
