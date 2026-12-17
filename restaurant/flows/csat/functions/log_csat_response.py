from _gen import *  # <AUTO GENERATED>
from functions.utterances import get_utterance


@func_description(
    "Call this function to log the customer satisfaction with agent. This says goodbye and ends the call."
)
@func_parameter(
    "csat_response", "whether or not the user said their issue was resolved"
)
def log_csat_response(conv: Conversation, flow: Flow, csat_response: bool):
    csat_response_value = "YES" if csat_response else "NO"
    conv.write_metric("CSAT_RESPONSE", csat_response_value, write_once=False)
    if conv.transcript_alternatives:
        conv.write_metric(
            "CSAT_RESPONSE_TRANSCRIPT",
            conv.transcript_alternatives[0],
            write_once=False,
        )
    else:
        conv.write_metric("CSAT_RESPONSE_TRANSCRIPT", "N/A", write_once=False)
    return {"utterance": get_utterance(conv, "CSAT_GOODBYE"), "hangup": True}
