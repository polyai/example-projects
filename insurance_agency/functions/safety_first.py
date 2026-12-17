from _gen import *  # <AUTO GENERATED>
from functions import policy

# What to do first, by hazard. Kept in code: a scraped or edited value must never change it.
# {n} is the emergency number (policy_emergency_number; blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise).
HAZARDS = {
    "injury": "Please call {n} now.",
    "road": (
        "Put your hazard lights on, and move away from traffic or behind the barrier only if "
        "it's safe. Don't argue with the other driver."
    ),
    "fire": "Get everyone out, and call {n} from outside. Don't go back in.",
    "gas": (
        "Leave the building now, and call the gas company or {n} from outside, never from a "
        "phone near the smell."
    ),
    "water_electric": (
        "Stay clear of water near outlets or wiring, and turn the water off at the main only if "
        "it's safe."
    ),
    "power_lines": "Stay well away from the power lines, and call {n}.",
    "danger": "If you're in danger, please call {n} now.",
}
ORDER = ["injury", "fire", "gas", "power_lines", "danger", "road", "water_electric"]
CAN_WAIT = (
    "Your claim report can wait until you're safe. Call us back whenever you're ready."
)


@func_description(
    "Someone is hurt or in danger right now (an injury, still on the road after a crash, a fire still burning, a gas smell, water near outlets, downed power lines). Call it before anything else; it gives you the safety line to say first. Not when it's over and everyone is safe."
)
@func_parameter(
    "hazards",
    "Comma-separated, any of: injury, road, fire, gas, water_electric, power_lines, danger.",
)
@func_parameter(
    "danger_now",
    "'true' only if someone is hurt or in danger at this moment. 'false' if it's over and everyone is safe (the fire is out, they're home after the crash, nobody needs help now).",
)
def safety_first(conv: Conversation, hazards: str, danger_now: str):
    if str(danger_now or "").strip().lower() == "false":
        conv.state.safety_line = ""
        return (
            "Nobody is in danger now, so there's no safety line to give. If they want to report "
            "it, call start_claim now with what happened."
        )
    said = {h.strip().lower() for h in str(hazards or "").replace(";", ",").split(",")}
    picked = [h for h in ORDER if h in said] or ["danger"]
    if "injury" in picked and "danger" in picked:
        picked.remove("danger")
    number = policy.emergency_number(conv)
    line = " ".join(HAZARDS[h] for h in picked)
    if not any(h in picked for h in ("injury", "fire", "power_lines", "danger", "gas")):
        line = f"{HAZARDS['danger']} {line}"
    line = line.format(n=number)
    # Only the safety instruction is said again at goodbye, never the claim line after it.
    conv.state.safety_line = line
    line = f"{line} {CAN_WAIT}"
    conv.write_metric("SAFETY_FIRST", ",".join(picked))
    return (
        f'SAFETY LINE: say it first, before anything else. Say: "{line}" Then wait for the '
        "caller; ask nothing about the claim until they're safe."
    )
