from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, school, tours


@func_description(
    "The caller wants to visit: a campus tour, or a place at an open day. Call it as soon as that's clear; the day they prefer goes to find_tour_slots."
)
@func_parameter(
    "visit",
    "'open_day' if they asked about an open day or open evening; otherwise 'tour'.",
)
def start_tour(conv: Conversation, visit: str):
    conv.write_metric("PRIMARY_INTENT", "VISIT")
    off = connector_flows.gate(conv, "book_tour")
    if off:
        return off
    tour = tours.request(conv)
    if tour["ref"]:
        return f"The visit is already booked ({tour['ref']}). Ask if there's anything else."
    wanted = school.visit_type(visit)
    if not wanted:
        return "visit must be 'tour' or 'open_day'. Call start_tour again with one of them."
    if wanted != tour["visit"]:
        tour = {**tour, "visit": wanted, "offered": []}
    conv.goto_flow("book_tour")
    tour["offered"], tour["slot"] = [], ""
    tours.save(conv, tour)
    if wanted == "open_day":
        # No day to ask about: the next open days are offered straight away.
        picked = tours.pick(conv, wanted, None, "")
        if picked:
            return (
                "If the caller named a date, call find_tour_slots with it instead. Otherwise: "
                + tours.offer(conv, tour, picked)
            )
        ask = (
            "No open day is free in the next four weeks. Say so and offer a campus tour or a "
            "message for the office team."
        )
    else:
        ask = (
            "If the caller has said which day or time of day suits, call find_tour_slots with it "
            "now. Otherwise ask which day suits them, and morning or afternoon."
        )
    return f"{ask}\n\n{tours.state(conv)}"
