from _gen import *  # <AUTO GENERATED>
from functions import policy

EMERGENCY_LINE = "Please hang up and call 911."


@func_description(
    "An emergency, danger, or anyone at risk of harm. Call it straight away, before anything else."
)
def emergency(conv: Conversation):
    conv.write_metric("EMERGENCY", write_once=True)
    line = policy.local_emergency(conv, EMERGENCY_LINE)
    conv.state.must_hear = line
    return f'EMERGENCY. Say only: "{line}" Nothing else this turn.'
