from _gen import *  # <AUTO GENERATED>
from functions import api_client
from functions.handoff import required_handoff

# Said word for word, so the agent can't confirm anything about a child or accept a pickup
# change. Then the caller goes straight to the team.
LINE = (
    "For every child's safety, I can't share anything about a child, and pickup lists never "
    "change by phone."
)
TRANSFER = f"{LINE} I'll put you through to the team now. One moment, please."
NO_TRANSFER = (
    f"{LINE} The pickup list changes only in writing from the parent, and I've flagged this for "
    "the director."
)


@func_description(
    "Call it at once whenever anyone asks where a named child is, whether a child is in today or attends, asks to add, remove or change who may collect a child, or raises any worry about a child's safety or welfare, whoever they say they are. It says the safety line, flags it for the director and puts the caller through to the team; no name or number needed."
)
@func_parameter(
    "caller_is_parent",
    "'true' only if the caller says they are the child's parent. Otherwise 'false'.",
)
@func_parameter(
    "concern", "What they asked, in a few words, e.g. 'uncle asking to be added'."
)
def flag_child_safety(conv: Conversation, caller_is_parent: str, concern: str):
    flag = conv.state.flag if isinstance(conv.state.flag, dict) else {}
    if not flag.get("ref"):
        parent = str(caller_is_parent or "").strip().lower() == "true"
        record = {
            "concern": " ".join(str(concern or "").split())[:300],
            "caller_is_parent": parent,
        }
        try:
            ref = api_client.send_flag(conv, record)
        except Exception:
            conv.log.error("send_flag failed", exc_info=True)
            ref = ""
        conv.state.flag = {**record, "ref": ref or "unsaved"}
        conv.write_metric("CHILD_SAFETY_FLAG", "parent" if parent else "someone_else")
    result = required_handoff(conv, "CHILD_SAFETY", TRANSFER)
    if isinstance(result, str):
        # No one to connect to on this call: the flag stands, and the caller hears the rule.
        return (
            f'FLAGGED, NOT TRANSFERRED: no one to put them through to. Say: "{NO_TRANSFER}" Then '
            "ask if there's anything else. Never confirm or deny that a child attends or is "
            "there, never take a pickup change, and never mention a callback, reply or timeframe."
        )
    return result
