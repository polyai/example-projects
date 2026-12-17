from _gen import *  # <AUTO GENERATED>
from functions import dates, emergency, repairs


@func_description(
    "Save what's wrong. Call it whenever the caller describes or corrects the problem, or answers a question this tool asked; it says what to ask next."
)
@func_parameter(
    "category",
    "One of: plumbing, electrical, hvac, structural, pest_control, appliance, security_vandalism, garage_door, gas_or_smell, intercom, keys_and_fobs, pool, snow_removal. Empty if unchanged.",
)
@func_parameter(
    "issue_summary",
    "What's wrong, briefly, in the caller's words. Empty if nothing new.",
)
@func_parameter(
    "hazard",
    "One of: none, no_heat, gas_smell, carbon_monoxide_alarm, fire_or_smoke, sparking_or_burning, flooding_or_ceiling_leak, sewage_backup, no_heat_freezing, break_in, cannot_lock_unit, person_trapped. 'none' unless the caller described one. Exactly one of these values.",
)
@func_parameter(
    "indoor_temperature_f",
    "For heating problems, the indoor temperature in Fahrenheit the caller gave, as a whole number, e.g. '60'. Empty if not given.",
)
@func_parameter(
    "priority",
    "The priority the topic's guide gives this problem: high, medium or low. Empty if unsure.",
)
@func_parameter(
    "already_answered",
    "'true' when the caller has already said what the first question about this problem asks (plumbing: dripping, running or flooding; electrical: the whole apartment or part of it; intercom: the handset or the entrance panel; keys and fobs: whether they're locked out; and so on), so it needn't be asked; pass the priority with it. Otherwise 'false'.",
)
def update_repair(
    conv: Conversation,
    flow: Flow,
    category: str,
    issue_summary: str,
    hazard: str,
    indoor_temperature_f: str,
    priority: str,
    already_answered: str,
):
    req = repairs.request(conv)
    if req["ticket"]:
        return (
            f"Work order {req['ticket']} is already open. For another problem, call "
            "start_repair first."
        )
    code = repairs.category_of(category)
    hz = repairs.hazard_of(hazard)
    temp = repairs.temperature_of(indoor_temperature_f)
    wanted = str(priority or "").strip().lower()
    bad = []
    if not dates.blank(category) and not code:
        bad.append("category must be exactly one of: " + ", ".join(repairs.CATEGORIES))
    if not hz:
        bad.append("hazard must be exactly one of: " + ", ".join(repairs.HAZARDS))
    if not dates.blank(indoor_temperature_f) and temp is None:
        bad.append("indoor_temperature_f must be a whole number of degrees, e.g. '60'")
    if not dates.blank(wanted) and wanted not in repairs.PRIORITIES:
        bad.append("priority must be high, medium or low")
    if bad:
        return "Not saved: " + "; ".join(bad) + ". Call update_repair again with those."
    answering = req["triage_asked"]
    if code and code != req["category"] and req["category"]:
        # A different problem: ask its own first question.
        req["triage_asked"] = req["triage_done"] = False
        answering = False
    if code:
        req["category"] = code
        if code in repairs.COMMON_AREA_CATEGORIES and req["building"]:
            req["unit"], req["location_ok"] = "common area", True
    summary = " ".join(str(issue_summary or "").split())
    if not dates.blank(summary):
        req["summary"] = summary
    if hz in emergency.TYPES:
        repairs.save(conv, req)
        return emergency.start(conv, hz, req)
    if hz == "no_heat":
        req["hazard"] = hz
    elif req["category"] != "hvac":
        # No heat stays no heat while it's a heating problem, whatever a later call passes.
        req["hazard"] = "none"
    if temp is not None:
        req["temp"] = temp
    answered = str(already_answered or "").strip().lower() == "true"
    if (
        not req["triage_asked"]
        and req["category"]
        and not repairs.triage_needed(req, answered)
    ):
        # What the caller said already answers the first question: take the priority now.
        req["triage_asked"] = answering = True
    if wanted in repairs.PRIORITIES and answering:
        # Only after the tool's first question: a priority set on a guess is dropped.
        req["priority_hint"] = wanted
    if answering:
        req["triage_done"] = True
    if not req["category"]:
        repairs.save(conv, req)
        return (
            "Not saved: category must be one of plumbing, electrical, hvac, structural, "
            "pest_control, appliance, security_vandalism, garage_door, gas_or_smell, intercom, "
            "keys_and_fobs, pool, snow_removal. Pick the closest and call update_repair again."
        )
    return repairs.next_step(conv, req)
