"""The safety steps for a danger at the caller's home, said word for word.

Fixed here, not variant attributes: a scraped sentence must never change what a caller with a
sounding carbon monoxide alarm is told. Used by give_safety_step and end_call.
"""

from _gen import *  # <AUTO GENERATED>
from functions import policy

STEPS = {
    "co_alarm": (
        "Please get everyone out to fresh air now and call {number} from outside. Stay out until the "
        "responders say it's safe."
    ),
    "gas": (
        "Please leave now, without switching anything on or off, and call the gas company or {number} "
        "from outside, never from a phone near the smell."
    ),
    "electrical": "Please get everyone out, call {number}, and don't touch the outlet or the panel.",
    "burst_pipe": (
        "Please stay clear of any water near outlets, and turn the water off at the main only if "
        "it's safe to reach."
    ),
    "hurt": "If anyone is hurt, please call {number} now.",
}
ORDER = ("co_alarm", "gas", "electrical", "hurt", "burst_pipe")


@func_description("[UTIL] Safety helpers, not callable directly")
def safety(conv: Conversation):
    return "Safety helpers module."


def kinds(value) -> list[str] | None:
    """The dangers named, in ORDER; None if any value isn't one of ORDER (or none given)."""
    named = [v.strip().lower() for v in str(value or "").split(",") if v.strip()]
    if not named or any(v not in ORDER for v in named):
        return None
    return [k for k in ORDER if k in named]


def step_for(conv, found: list[str]) -> str:
    """The steps, with the store's emergency number (policy.emergency_number)."""
    number = policy.emergency_number(conv)
    return " ".join(STEPS[k].format(number=number) for k in found)


def given(conv, found: list[str]) -> None:
    conv.state.safety_step = step_for(conv, found)


def goodbye_lead(conv) -> str:
    """The safety step given on this call, said again before the goodbye: a goodbye in the
    same turn would otherwise replace it."""
    step = str(conv.state.safety_step or "").strip()
    return f"Just to repeat: {step}" if step else ""
