from _gen import *  # <AUTO GENERATED>
from functions import dates


def goodbye_line(conv) -> str:
    """The goodbye. A safety instruction still standing (safety_first, unless a claim since
    says nobody is hurt and nothing is still happening) is said once more first; nothing else
    is repeated."""
    name = dates.attr(conv, "site_name")
    goodbye = (
        f"Thanks for calling {name}. Take care."
        if name
        else "Thanks for calling. Take care."
    )
    safety = str(conv.state.safety_line or "").strip()
    return f"{safety} {goodbye}" if safety else goodbye


@func_description(
    "[Agent Behaviour] Say goodbye and end the call, once the caller has said they need nothing else, or says goodbye. Say nothing yourself first."
)
def goodbye_and_hangup(conv: Conversation):
    conv.state.agent_hangup = True
    return {"utterance": goodbye_line(conv), "hangup": True}
