from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_csat_enabled
from functions.utterances import get_utterance


@func_description(
    "Silently play goodbye on goodbye or no to the latest further-help question. No to a later task offer answers that offer, never ends the call."
)
def end_call(conv: Conversation):
    # Ask the satisfaction question once per call: a second goodbye (after a follow-up,
    # or a goodbye said during the question itself) just ends the call.
    if not get_csat_enabled(conv) or conv.state.csat_offered:
        return {"utterance": get_utterance(conv, "CSAT_GOODBYE"), "hangup": True}
    conv.state.csat_offered = True
    conv.write_metric("CSAT_OFFERED", write_once=False)
    conv.goto_flow("csat")
