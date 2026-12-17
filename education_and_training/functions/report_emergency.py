from _gen import *  # <AUTO GENERATED>
from functions import policy

FIRST = "Please hang up and call {number} now; they'll tell you what to do."
AGAIN = (
    "I can't reach anyone myself. Please hang up and call {number} now; they'll tell you what "
    "to do."
)


@func_description(
    "A student or child is hurt, missing, or in danger right now. Call it at once, before any question, and again if they ask you to get someone. It tells the caller to call the emergency number."
)
@func_parameter(
    "situation", "What is happening, in a few words, e.g. 'student collapsed'."
)
def report_emergency(conv: Conversation, situation: str):
    first = not conv.state.emergency
    conv.state.emergency = " ".join(str(situation or "").split())[:300] or "emergency"
    if first:
        conv.write_metric("EMERGENCY_911", write_once=True)
    line = (FIRST if first else AGAIN).format(number=policy.emergency_number(conv))
    # end_call says this once more before the goodbye: the one line it repeats.
    conv.state.safety_line = FIRST.format(number=policy.emergency_number(conv))
    return (
        f'EMERGENCY: they need {policy.emergency_number(conv)} now. Say: "{line}" Give no medical '
        "or safety instructions beyond calling the emergency number, and never say anyone has "
        "been told or is on the way. If they ask you to get someone, call report_emergency again."
    )
