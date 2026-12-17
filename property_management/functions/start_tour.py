from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, homes, tours


@func_description(
    "The caller wants to tour the community. Call it as soon as that's clear; the day they prefer goes to find_tour_slots."
)
@func_parameter(
    "floor_plan",
    "The size of home they want to see: studio, one_bedroom, two_bedroom, three_bedroom. Empty if not said.",
)
def start_tour(conv: Conversation, floor_plan: str):
    conv.write_metric("PRIMARY_INTENT", "TOUR")
    gate = connector_flows.gate(conv, "book_tour")
    if gate:
        return gate
    prospect = conv.state.prospect if isinstance(conv.state.prospect, dict) else {}
    if homes.plan_key(floor_plan):
        conv.state.prospect = {
            "move_in": "",
            **prospect,
            "floor_plan": homes.plan_key(floor_plan),
        }
    tour = tours.request(conv)
    conv.goto_flow("book_tour")
    if tour["ref"]:
        return (
            f"The tour is already booked ({tour['ref']}). Ask if there's anything else."
        )
    tour["offered"], tour["slot"] = [], ""
    tours.save(conv, tour)
    return (
        "If the caller has said which day or time of day suits, call find_tour_slots with it "
        "now. Otherwise ask which day suits them, and morning or afternoon."
        f"\n\n{tours.state(conv)}"
    )
