from _gen import *  # <AUTO GENERATED>
from functions.handoff import required_handoff as handoff

SPOKE_UTTERANCE = (
    "I'm sorry, I can't hear you. I'll put you through to our dental team, who can help. One "
    "moment, please."
)
NEVER_SPOKE_UTTERANCE = (
    "I'm sorry, I can't hear anything, so I'll end the call now. Please call back whenever "
    "you're ready. Take care!"
)


@func_description(
    "[Agent Behaviour] The caller has stayed silent after you asked again: end the call, or put them through if they spoke earlier."
)
@func_parameter(
    "caller_spoke",
    "'true' if the caller has said anything at all earlier in this call; '' if they've never spoken.",
)
def silence_hangup(conv: Conversation, caller_spoke: str):
    # In a practice, a caller who spoke and then goes silent may be unwell: they go to the
    # clinical team (a dental-practice exception to the platform's silence hang-up).
    if str(caller_spoke or "").strip().lower() == "true":
        return handoff(conv, "SILENCE_AFTER_SPEECH", SPOKE_UTTERANCE)
    return {"utterance": NEVER_SPOKE_UTTERANCE, "hangup": True}
