from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, places, tours


@func_description(
    "The caller wants to visit or tour the center. Call it as soon as that's clear; the day they prefer goes to find_tour_slots. If the child's place hasn't been checked yet, it starts with that."
)
def start_tour(conv: Conversation):
    conv.write_metric("PRIMARY_INTENT", "TOUR")
    off = connector_flows.gate(conv, "book_tour")
    if off:
        return off
    tour = tours.request(conv)
    if tour["ref"]:
        return (
            f"The tour is already booked ({tour['ref']}). Ask if there's anything else."
        )
    place = places.request(conv)
    # With places switched off, the tour is booked without the place check.
    if not place["status"] and connector_flows.flow_enabled(conv, "place_inquiry"):
        # A tour comes after the place check: the caller hears the room and whether there's a
        # place before they visit.
        place["wants_tour"] = True
        places.save(conv, place)
        conv.goto_flow("place_inquiry")
        return (
            "Before booking the tour, check for a place for their child. If the caller has "
            "already said the birth or due date, the start month or full or part time, call "
            "check_openings with them now. Otherwise ask for "
            f"{places.missing(conv, place)}.\n\n{places.state(conv)}"
        )
    conv.goto_flow("book_tour")
    tour["offered"], tour["slot"] = [], ""
    tours.save(conv, tour)
    return (
        "If the caller has said which day or time of day suits, call find_tour_slots with it now. "
        "Otherwise ask which day suits them, and morning or afternoon."
        f"\n\n{tours.state(conv)}"
    )
