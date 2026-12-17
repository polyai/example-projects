"""Shared by the late checkout and housekeeping flows: the entry gate for a guest staying now,
and the room number check."""

from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv, stays
from functions.handoff import required_handoff as handoff

MAX_ROOM_MISSES = (
    2  # room numbers that don't match the guest's stay before the front desk
)


@func_description("[UTIL] In-house guest helpers, not callable directly")
def in_house(conv: Conversation):
    return "In-house guest helpers module."


def no_stay(conv, task: str) -> str:
    conv.write_metric("NO_STAY_IN_HOUSE", task)
    conv.exit_flow()
    return (
        "There's no stay in house under this name and number. Tell the caller you can't find a "
        "current stay under those details, and offer to take a message for the front desk (call "
        "start_message if they want one). Never say who is in any room."
    )


def entry(conv, flow, task: str, step: str, ask: str) -> str:
    """Entry gate for a task on the guest's current stay: verify, then find the stay."""
    gate = connector_flows.gate(conv, task)
    if gate:
        return gate
    conv.write_metric(f"{task.upper()}_FLOW_INITIATED", write_once=True)
    if not stays.stay_in_house(conv):
        return no_stay(conv, task)
    flow.goto_step(step, "caller verified")
    conv.state.room_misses = 0
    conv.state.room_checked = False
    return f"The caller is staying with us. {ask}"


def check_room(conv, room_number, tool: str):
    """None when the room number matches the guest's stay; otherwise what to say (a retry with
    the attempt count, then the front desk). The room on file is never said."""
    stay = stays.stay_in_house(conv)
    if stays.blank(room_number):
        return f"Ask for their room number, then call {tool} with it. Never say which room they're in."
    if stay and stays.room_matches(stay, room_number):
        if not stay[
            "room_number"
        ]:  # the mock's demo stay: the room is the one they said
            conv.state.guest_room = idnv.digits_of(room_number)
        return None
    misses = int(conv.state.room_misses or 0) + 1
    conv.state.room_misses = misses
    if misses >= MAX_ROOM_MISSES:
        return handoff(
            conv,
            "ROOM_MISMATCH",
            "I'm sorry, I can't match that room number to your stay. Let me put you through to "
            "the front desk, who can help. One moment please.",
        )
    return (
        f"ROOM NOT MATCHED (attempt {misses} of {MAX_ROOM_MISSES}): that room number doesn't "
        "match the stay under their name. Ask them to check the room number; never say which "
        f"room it is or who is in the room they said. Then call {tool} again with whatever they "
        "say, even if it's the same."
    )
