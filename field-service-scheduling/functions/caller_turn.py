"""Caller-turn helpers for service entry."""

from _gen import *  # <AUTO GENERATED>
from runtime.history import UserInput

__all__ = ["current_words"]


def current_words(conv, fallback=""):
    """The caller's words this turn, kept as the problem description: the latest caller entry
    in the history, else `fallback`. Content only: never a check that the caller replied, never
    a turn count, and never used to word a line or decide what the agent says."""
    try:
        history = list(conv.history)
    except Exception:
        history = []
    for entry in reversed(history):
        if (
            isinstance(entry, UserInput)
            and isinstance(entry.text, str)
            and entry.text.strip()
        ):
            return entry.text
    return fallback if isinstance(fallback, str) else ""


@func_description("[UTIL] Current caller turn helpers, not callable directly")
def caller_turn(conv: Conversation):
    return "Current caller turn helpers."
