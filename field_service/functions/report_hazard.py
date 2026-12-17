"""Safety lines, held in code so the wording stays exactly as each client signed it off.

Gas, carbon monoxide and fire end the call after the line, so the caller isn't kept inside on
the phone. An electrical hazard is followed by the emergency team. A medical emergency is told
to hang up and call the emergency number. The lines are written with 911, and
policy.local_emergency swaps in the business's number."""

from _gen import *  # <AUTO GENERATED>
from functions import policy
from functions.handoff import required_handoff as handoff
from functions.hangup import hang_up_on

ELECTRICAL_SAFETY = (
    "Please keep everyone away from it, and if you see smoke or flames, leave the house and "
    "call 911."
)
SAFETY_LINES = {
    "gas": (
        "Please leave the house right away, and once you're outside, call 911 or your gas "
        "company's emergency line. Don't switch anything on or off on your way out."
    ),
    "co_alarm": "Please get everyone out of the house now, and call 911 once you're outside.",
    "fire": "Please get everyone out now and call 911.",
    "electrical": f"{ELECTRICAL_SAFETY} I'll put you through to our emergency team now.",
    "medical": "Please hang up and call 911.",
}


@func_description("[UTIL] Not callable directly; use handle_service_request.")
@func_parameter(
    "hazard",
    "gas=gas smell; co_alarm=CO alarm; fire=smoke/fire; electrical=sparks/burning smell or water on an outlet/switch/panel; medical=injury/not breathing.",
)
def report_hazard(conv: Conversation, hazard: str):
    key = str(hazard or "").strip().lower()
    if key not in SAFETY_LINES:
        conv.log.warning(
            "Unsupported hazard category; no safety route performed", hazard=key
        )
        return {
            "content": "No safety route was performed: the hazard category is unsupported. "
            "Do not substitute electrical danger. If the caller actually reports a supported "
            "active hazard, call report_hazard immediately with one of: "
            + ", ".join(SAFETY_LINES)
            + ". A leak or other "
            "urgent repair without reported danger uses start_make_appointment; otherwise "
            "clarify the actual problem. Do not claim a safety transfer or give an invented safety line."
        }
    line = policy.local_emergency(conv, SAFETY_LINES[key])
    conv.write_metric("SAFETY_HAZARD", key)
    conv.state.must_hear = (
        line  # hangup says this safety line once more, then forgets it
    )
    conv.state.task = ""
    if conv.current_flow:
        conv.exit_flow()
    if key == "electrical":
        result = handoff(conv, "SAFETY_HAZARD", line, "EMERGENCY")
        if isinstance(result, str):
            # No one to put them through to: the safety step still comes first, without the
            # promise of a transfer.
            safety = policy.local_emergency(conv, ELECTRICAL_SAFETY)
            conv.state.must_hear = safety
            return (
                "No transfer happened: there is no one to connect the caller to on this call. "
                f'Say first: "{safety}" Then say you can\'t connect them on this '
                "call, and keep helping with anything else."
            )
        return result
    return hang_up_on(line)
