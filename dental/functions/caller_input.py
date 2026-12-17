"""Shared caller-input helpers. The transcript is never read here: whether the caller
agreed to something is the model's call, from the step prompt."""

from _gen import *  # <AUTO GENERATED>
from runtime.history import AgentResponse, UserInput

__all__ = ["AgentResponse", "UserInput"]


@func_description("[UTIL] Shared caller-input helpers, not callable directly")
def caller_input(conv: Conversation):
    return "Caller input utility module."
