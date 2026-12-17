import functions.safety as safety_lines
from _gen import *  # <AUTO GENERATED>
from functions import jobs


@func_description(
    "Save what the job is: the service, whether there's a usable spare, the vehicle, and whether anyone is hurt or in danger. Call it whenever the caller gives or changes any of these. It says what to ask next, speaks any safety step itself, and gives the price and the question once the job is complete."
)
@func_parameter(
    "service",
    "One of: tow, jump_start, lockout, tire_change. Work it out from what the caller said (a vehicle that broke down, died or won't move is tow; a dead battery is jump_start; keys locked in is lockout; a flat with a spare is tire_change). Empty if not clear yet.",
)
@func_parameter(
    "has_spare",
    "For a flat tire only: 'yes' if they have a usable spare, 'no' if they have none or it's flat too. Empty if not said.",
)
@func_parameter(
    "vehicle_type",
    "One of: car, suv, minivan, pickup, van, motorcycle (also a scooter or motorbike), rv (a motorhome or camper), box_truck (a moving truck), semi (a big rig or tractor-trailer), trailer, other. Set it from the vehicle the caller describes ('a 2015 Harley' is motorcycle). Empty if not said.",
)
@func_parameter(
    "vehicle",
    "The vehicle's year, make, model and color, as the caller said them. Empty if not given.",
)
@func_parameter(
    "safety",
    "One of: none (nobody hurt and they're off the road or somewhere safe), highway_shoulder, traffic_lane (stopped in a lane of traffic), injury_or_fire (anyone hurt, smoke or fire), locked_in_child_or_pet. Empty if they haven't said.",
)
def update_job(
    conv: Conversation,
    flow: Flow,
    service: str,
    has_spare: str,
    vehicle_type: str,
    vehicle: str,
    safety: str,
):
    j = jobs.job(conv)
    if j["logged"]:
        return (
            f"Job {jobs.say_reference(j['logged']['ref'])} is already logged; don't log another. "
            "For anything else about it, take a message with start_message."
        )
    bad = jobs.bad_values(
        service=(service, jobs.SERVICES),
        has_spare=(has_spare, ("yes", "no")),
        vehicle_type=(vehicle_type, jobs.VEHICLE_TYPES),
    )
    if bad:
        return bad
    if safety_lines.bad_kind(safety):
        return safety_lines.BAD_KIND
    wanted = jobs.service_of(service)
    if wanted:
        j["service"] = wanted
    spare = jobs.yes_no(has_spare)
    if spare and j["service"] in ("tire_change", "tow", ""):
        j["has_spare"] = spare
        # A flat with no usable spare is a tow, and the caller hears why once.
        if spare == "no":
            j["service"] = "tow"
            if not j["no_spare_said"]:
                j["no_spare_said"], j["no_spare_due"] = True, True
        else:
            # A spare after all: the flat is a tire change again, with no no-spare line,
            # unless the caller asked for the tow ("I have one, but just tow it").
            if j["no_spare_said"] and j["service"] == "tow" and not wanted:
                j["service"] = "tire_change"
            j["no_spare_due"] = False
    vt = str(vehicle_type or "").strip().lower()
    if vt in jobs.VEHICLE_TYPES:
        j["vehicle_type"] = vt
    described = jobs.clean(vehicle)
    if described:
        j["vehicle"] = described

    kind = safety_lines.kind_of(safety)
    if kind and not (kind == "none" and j["safety"] not in ("", "none")):
        j["safety"] = kind
    if kind and kind != "none" and not safety_lines.already_said(conv, kind):
        safety_lines.mark(conv, kind)
        jobs.save(conv, j)
        return f"{safety_lines.step(conv, kind)}\n\n{jobs.job_state(conv, j)}"
    return jobs.offer_next(conv, j)
