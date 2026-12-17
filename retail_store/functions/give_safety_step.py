from _gen import *  # <AUTO GENERATED>
from functions import safety


@func_description(
    "A danger at the caller's home right now: a carbon monoxide alarm sounding, a gas smell, sparking, smoke, a burning smell or a hot outlet or panel, a burst pipe, or someone hurt. Call it at once, before you say anything else: it gives you the safety step to say. Only for a danger happening now: a caller buying or asking about an alarm, detector, heater or clamp is not one, and nor is a dead or loose outlet with none of these signs."
)
@func_parameter(
    "danger",
    "Every danger the caller described: co_alarm, gas, electrical, burst_pipe or hurt, comma-separated, e.g. 'co_alarm' or 'burst_pipe, hurt'.",
)
def give_safety_step(conv: Conversation, danger: str):
    found = safety.kinds(danger)
    if found is None:
        return (
            f"danger must be one or more of: {', '.join(safety.ORDER)}, comma-separated. Call "
            "give_safety_step again now, before saying anything, with the ones the caller "
            "described."
        )
    conv.write_metric("SAFETY_STEP", ",".join(found))
    safety.given(conv, found)
    return (
        "SAFETY STEP: this is your whole reply, before anything else. Say: "
        f'"{conv.state.safety_step}" Then say nothing else this turn. Until the caller says '
        "everyone is safe, say nothing about stock, holds or products and ask no question; if "
        "they ask, give the safety step again. Never say an alarm may be faulty or mention its "
        "batteries. Give no repair instructions."
    )
