import functions.safety as safety_lines
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, dates, jobs


@func_description(
    "The caller needs roadside help: a tow, a jump start, a lockout or a tire change, or their vehicle has broken down. Call it as soon as that's clear, before you reply; then pass what they've said to the job tools."
)
@func_parameter(
    "safety",
    "One of: none (nobody hurt and they're off the road or somewhere safe), highway_shoulder, traffic_lane (stopped in a lane of traffic), injury_or_fire (anyone hurt, smoke or fire), locked_in_child_or_pet. Empty if they haven't said. A vehicle on a highway is highway_shoulder unless it's in a lane.",
)
def start_dispatch(conv: Conversation, safety: str):
    conv.write_metric("PRIMARY_INTENT", "ROADSIDE_JOB")
    off = connector_flows.gate(conv, "dispatch")
    if off is not None:
        return off
    j = jobs.job(conv)
    if j["logged"]:
        conv.goto_flow("take_message")
        return (
            f"Job {jobs.say_reference(j['logged']['ref'])} is already logged on this call; don't "
            "log another. For anything more about it, call start_message with topic job_status."
        )
    if conv.current_flow == "dispatch":
        return "You're already on this job; carry on with the job tools."
    if safety_lines.bad_kind(safety):
        return safety_lines.BAD_KIND
    kind = safety_lines.kind_of(safety)
    if kind:
        j["safety"] = kind
    jobs.save(conv, j)
    conv.goto_flow("dispatch")
    if kind and kind != "none" and not safety_lines.already_said(conv, kind):
        # The safety step is the first thing said, before any question.
        safety_lines.mark(conv, kind)
        jobs.save(conv, j)
        also = "; where the vehicle is and the city to update_location"
        return f"{safety_lines.step(conv, kind, also)}\n\n{jobs.job_state(conv, j)}"
    name = dates.attr(conv, "site_name")
    assistant = (
        f"I'm {name}'s virtual assistant." if name else "I'm a virtual assistant."
    )
    return (
        "Help the caller with a roadside job. Before you reply, pass everything they've already "
        "said: the service, a spare, the vehicle, or anyone hurt or in danger to update_job; "
        "where the vehicle is, the city, the tow destination or the miles to update_location; "
        "their name or number to update_contact. Work the service out yourself: a vehicle that "
        "broke down, died or won't move is a tow. Always call update_job, with what you know. "
        "Prices come only from the tools. In this reply, also: if they asked whether you're a "
        f'person or a bot, say "{assistant}"; if they offered a card number, say we never take '
        "card numbers over the phone (how to pay comes only from the knowledge base)."
        f"\n\n{jobs.job_state(conv, j)}"
    )
