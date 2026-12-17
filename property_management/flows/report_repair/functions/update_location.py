from _gen import *  # <AUTO GENERATED>
from functions import api_client, repairs
from functions.handoff import required_handoff as handoff


@func_description(
    "Check the building and apartment against the roster. Call it once you have both, and again straight away after any correction, even one said in passing."
)
@func_parameter("building", "The building name or street as the caller said it.")
@func_parameter(
    "unit",
    "The apartment number as digits and letters only (e.g. '302', '3C'; 'three oh two' is '302'), or 'common area' for a hallway, garage, laundry room or other shared space. Empty if not said.",
)
def update_location(conv: Conversation, flow: Flow, building: str, unit: str):
    req = repairs.request(conv)
    if req["ticket"]:
        return (
            f"Work order {req['ticket']} is already open. For another problem, call "
            "start_repair first."
        )
    name = api_client.match_building(conv, building) or (
        req["building"] if not str(building or "").strip() else ""
    )
    u = repairs.normalise_unit(unit)
    if str(unit or "").strip() and not u:
        repairs.save(conv, req)
        return (
            "unit must be the apartment number as digits and letters only (e.g. '302', '3C') or "
            "'common area'. Call update_location again with it, or ask which apartment."
            f"\n\n{repairs.request_state(conv)}"
        )
    u = u or req["unit"]
    if req["category"] in repairs.COMMON_AREA_CATEGORIES:
        u = "common area"
    was = (req["building"], req["unit"]) if req["location_ok"] else None

    miss = ""
    if not name:
        names = ", ".join(api_client.building_names(conv))
        miss = (
            f"That building isn't one we manage. Our buildings are {names}. Ask which one they "
            "live in"
        )
    elif not u:
        repairs.save(conv, {**req, "building": name})
        return (
            f"Saved the building, {name}. Ask which apartment, or 'common area' for a shared "
            f"space, then call update_location again.\n\n{repairs.request_state(conv)}"
        )
    elif u != "common area" and not api_client.has_unit(conv, name, u):
        miss = (
            f"{name} has no apartment {u}; its apartments are {api_client.unit_range(conv, name)}. "
            "Tell the caller and ask them to check the apartment number. Never put in a work "
            "order for an apartment that isn't on the roster"
        )
    if miss:
        req["location_misses"] += 1
        req["location_ok"] = False
        repairs.save(conv, req)
        if req["location_misses"] >= repairs.MAX_LOCATION_MISSES:
            return handoff(
                conv,
                "LOCATION_NOT_FOUND",
                "I'm sorry, I can't find that apartment on our list. Let me put you through to "
                "the office. One moment please.",
            )
        return (
            f"NOT FOUND (attempt {req['location_misses']} of {repairs.MAX_LOCATION_MISSES}): "
            f"{miss}. Then call update_location again with whatever they say, even if it's "
            f"the same.\n\n{repairs.request_state(conv)}"
        )

    req["building"], req["unit"], req["location_ok"] = name, u, True
    if was and was != (name, u):
        where = "a common area" if u == "common area" else f"apartment {u}"
        lead = f"This is a correction. Begin your reply with exactly: 'Got it, {where} at {name}.'"
        return repairs.next_step(conv, req, lead)
    return repairs.next_step(conv, req)
