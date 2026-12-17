from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, tours


@func_description(
    "The caller wants to visit or tour the venue. Call it as soon as that's clear; the day they prefer goes to find_tour_slots."
)
def start_tour(conv: Conversation):
    gate = connector_flows.gate(conv, "book_tour")
    if gate:
        return gate
    tour = tours.request(conv)
    conv.write_metric("PRIMARY_INTENT", "TOUR")
    conv.goto_flow("book_tour")
    if tour["ref"]:
        return (
            f"The tour is already booked ({tour['ref']}). Ask if there's anything else."
        )
    tour["offered"], tour["slot"] = [], ""
    tours.save(conv, tour)
    return (
        "If the caller has said which day or time of day suits, call find_tour_slots with it now. "
        "Otherwise ask which day suits them, and morning or afternoon."
        f"\n\n{tours.state(conv)}"
    )
