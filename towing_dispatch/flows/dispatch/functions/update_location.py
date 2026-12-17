import functions.safety as safety_lines
from _gen import *  # <AUTO GENERATED>
from functions import jobs


@func_description(
    "Save where the vehicle is and, for a tow, where it's going. Call it whenever the caller gives or corrects the location, the city, the tow destination or the miles. It checks the service area, tells you when to read the location back, and what to ask next."
)
@func_parameter(
    "location",
    "Where the vehicle is, without the city: the street address (e.g. '2214 Marlow Court') or cross streets, or the highway, direction and nearest exit. If they've only named a kind of place ('my driveway', 'a parking lot'), leave it empty and ask for the address. Never the tow destination. Empty if not given.",
)
@func_parameter(
    "location_type",
    "One of: street, parking_lot, highway (any interstate, freeway, highway or its shoulder). Empty if not clear.",
)
@func_parameter(
    "city",
    "The city the vehicle is in, the city name only. Never the tow destination's city. Empty if not given.",
)
@func_parameter(
    "destination",
    "For a tow: the street address and city to tow it to. If they've only named a kind of place ('my mechanic', 'home'), leave it empty and ask for the address. Empty if not given.",
)
@func_parameter(
    "miles",
    "For a tow: the caller's rough estimate of the miles, as digits (e.g. '12'), or 'unknown' if they said they don't know. Empty if not asked yet.",
)
def update_location(
    conv: Conversation,
    flow: Flow,
    location: str,
    location_type: str,
    city: str,
    destination: str,
    miles: str,
):
    j = jobs.job(conv)
    if j["logged"]:
        return (
            f"Job {jobs.say_reference(j['logged']['ref'])} is already logged; don't log another. "
            "For anything else about it, take a message with start_message."
        )
    bad = jobs.bad_values(location_type=(location_type, jobs.LOCATION_TYPES))
    if bad:
        return bad
    loc = jobs.clean(location)
    if loc:
        j["location"] = loc
    lt = str(location_type or "").strip().lower()
    if lt in jobs.LOCATION_TYPES:
        j["location_type"] = lt
    place = jobs.clean(city)
    dest = jobs.clean(destination)
    if place:
        j["city"] = jobs.city_name(conv, place)
    if dest:
        j["destination"] = dest
    error = jobs.take_miles(conv, j, miles)
    if error:
        jobs.save(conv, j)
        return error

    # A vehicle on a highway: the highway safety step comes first, given by the tool.
    serious = ("highway_shoulder", "traffic_lane", "injury_or_fire")
    if j["location_type"] == "highway" and not any(
        safety_lines.already_said(conv, k) for k in serious
    ):
        if j["safety"] in ("", "none"):
            j["safety"] = "highway_shoulder"
        safety_lines.mark(conv, "highway_shoulder")
        jobs.save(conv, j)
        return f"{safety_lines.step(conv, 'highway_shoulder')}\n\n{jobs.job_state(conv, j)}"
    return jobs.offer_next(conv, j)
