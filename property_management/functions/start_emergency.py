from _gen import *  # <AUTO GENERATED>
from functions import emergency, repairs
from functions.start_repair import start_repair


@func_description(
    "An emergency: a gas smell, a carbon monoxide alarm, smoke or fire, sparking or burning, flooding or water through a ceiling, sewage backing up, no heat in freezing weather, a break-in, an apartment door that won't lock, or someone trapped. Call it at once, before you say anything else; it gives the safety step your reply starts with. No heat when it isn't freezing, and a garage door stuck open, are repairs: start_repair."
)
@func_parameter(
    "hazard",
    "One of: gas_smell, carbon_monoxide_alarm, fire_or_smoke, sparking_or_burning, flooding_or_ceiling_leak, sewage_backup, no_heat_freezing, break_in, cannot_lock_unit, person_trapped.",
)
def start_emergency(conv: Conversation, hazard: str):
    req = repairs.request(conv)
    kind = repairs.hazard_of(hazard)
    if not str(hazard or "").strip() or not kind:
        return (
            "hazard must be exactly one of: "
            + ", ".join(sorted(emergency.TYPES))
            + ". Call "
            "start_emergency again now with the one that fits, before you say anything."
        )
    if kind not in emergency.TYPES:
        # No heat, a garage door stuck open and the like are repairs, not emergencies.
        result = start_repair(conv)
        return (
            "That isn't one of the emergencies, so it's a repair: carry on with the repair "
            f"tools, and don't call start_emergency for it again.\n\n{result}"
        )
    carry = None if req["ticket"] else req
    return emergency.start(conv, kind, carry)
