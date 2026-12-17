"""Roadside safety: the kinds, the lines the tools give, and the reminder at the end.

The lines are fixed here, not variant attributes: a scraped sentence must never change what
a caller stuck on a highway shoulder is told. Only the emergency number comes from
policy_emergency_number ({num} below; blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise). The tools
return the first line for the agent to say before anything else (step), and the job's done
line and end_call repeat the reminder, so a goodbye in the same turn never replaces it.
TEMPLATE: have your dispatch team check them.
"""

from _gen import *  # <AUTO GENERATED>
from functions import policy

KINDS = (
    "none",
    "highway_shoulder",
    "traffic_lane",
    "injury_or_fire",
    "locked_in_child_or_pet",
)

FIRST_LINE = {
    "highway_shoulder": (
        "Please call {num} now. Then, if it's safe, get out on the side away from traffic and wait "
        "behind the barrier. If getting out isn't safe, stay in with your seat belt on and your "
        "hazard lights on."
    ),
    "traffic_lane": (
        "Please call {num} now. Keep your hazard lights on, and never stand between the vehicle "
        "and traffic."
    ),
    "injury_or_fire": (
        "Please call {num} now. If the vehicle is smoking, get everyone well away from it."
    ),
    "locked_in_child_or_pet": "Please call {num} now.",
}
FOLLOW_UP = {
    "highway_shoulder": "Tell me when you're somewhere safe.",
    "traffic_lane": "Tell me once you've called.",
    "injury_or_fire": "Tell me once you've called.",
    "locked_in_child_or_pet": "Tell me once you've called, and I'll carry on with the lockout.",
}
REMINDER = {
    "highway_shoulder": "Please stay behind the barrier, away from traffic.",
    "traffic_lane": "Please make sure you've called {num}, and stay clear of traffic.",
    "injury_or_fire": "Please make sure you've called {num}.",
    "locked_in_child_or_pet": "Please make sure you've called {num}.",
}


@func_description("[UTIL] Roadside safety lines, not callable directly")
def safety(conv: Conversation):
    return "Roadside safety module."


def with_number(conv, line: str) -> str:
    """A safety line with the emergency number for this agent."""
    return line.replace("{num}", policy.emergency_number(conv))


def step(conv, kind: str, also: str = "") -> str:
    """The safety step as data: the line the agent says first, with nothing before it and no
    other question that turn. `also` names any extra job details to pass on the next turn."""
    return (
        "SAFETY STEP: this comes first in your reply, before anything else. Say: "
        f'"{with_number(conv, FIRST_LINE[kind])} {FOLLOW_UP[kind]}" Then wait for their reply, asking nothing else '
        "this turn. When they reply, pass everything they've said so far to the job tools (the "
        f"service too: a vehicle that broke down or died is a tow{also}), and ask for what the "
        "NEXT line says."
    )


def kind_of(value) -> str:
    """The safety kind the model passed, one of KINDS (case-insensitive); "" for anything
    else."""
    text = str(value or "").strip().lower()
    return text if text in KINDS else ""


BAD_KIND = (
    "safety must be one of: none, highway_shoulder, traffic_lane, injury_or_fire, "
    "locked_in_child_or_pet. Pick the one that fits what the caller said (ask if it isn't "
    "clear), then call again."
)


def bad_kind(value) -> bool:
    """True when a non-empty value isn't one of KINDS."""
    text = str(value or "").strip().lower()
    return text not in ("", "na", "n/a", "null", "unknown") and text not in KINDS


def reminder(conv) -> str:
    """The reminder for the most serious safety case raised on this call, or ""."""
    said = conv.state.safety_kinds if isinstance(conv.state.safety_kinds, list) else []
    for kind in (
        "injury_or_fire",
        "traffic_lane",
        "locked_in_child_or_pet",
        "highway_shoulder",
    ):
        if kind in said:
            return with_number(conv, REMINDER[kind])
    return ""


def mark(conv, kind: str) -> None:
    said = conv.state.safety_kinds if isinstance(conv.state.safety_kinds, list) else []
    if kind not in said:
        conv.state.safety_kinds = said + [kind]


def already_said(conv, kind: str) -> bool:
    said = conv.state.safety_kinds if isinstance(conv.state.safety_kinds, list) else []
    return kind in said
