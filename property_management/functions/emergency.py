"""Emergencies: the hazards, the safety lines and the report's state.

Shared by start_emergency, update_repair (a problem that turns out to be an emergency) and
flag_emergency. The safety lines are fixed here, not variant attributes: a scraped sentence
must never change what a resident with a gas leak or a carbon monoxide alarm is told. Only the
emergency number comes from policy_emergency_number ({num} below; blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK,
112 otherwise).
Gas, carbon monoxide, fire or smoke: get out and call the emergency number first. Every
emergency is then flagged as an emergency work order and put through to the on-call
maintenance team (ON_CALL in config/handoffs.yaml), at any hour.
TEMPLATE: have your maintenance team check the lines.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, idnv, policy

TYPES = (
    "gas_smell", "carbon_monoxide_alarm", "fire_or_smoke", "sparking_or_burning",
    "flooding_or_ceiling_leak", "sewage_backup", "no_heat_freezing", "break_in",
    "cannot_lock_unit", "person_trapped",
)  # fmt: skip
GET_OUT_TYPES = ("gas_smell", "carbon_monoxide_alarm", "fire_or_smoke")
CATEGORY = {
    "gas_smell": "gas_or_smell",
    "carbon_monoxide_alarm": "gas_or_smell",
    "fire_or_smoke": "gas_or_smell",
    "sparking_or_burning": "electrical",
    "flooding_or_ceiling_leak": "plumbing",
    "sewage_backup": "plumbing",
    "no_heat_freezing": "hvac",
    "break_in": "security_vandalism",
    "cannot_lock_unit": "security_vandalism",
    "person_trapped": "security_vandalism",
}
MAX_UNCLEAR_PHONE = 3
WHERE = "Which building and apartment are you in?"

FIRST_REPLY = {
    "gas_smell": (
        "Please leave the apartment now, don't switch anything on or off, and call {num} or the "
        "gas company once you're outside."
    ),
    "carbon_monoxide_alarm": "Please get everyone out now, and call {num} once you're outside.",
    "fire_or_smoke": "Please get everyone out now, and call {num} once you're outside.",
    "sparking_or_burning": (
        "Please don't touch it, and keep everyone away from it. If there's smoke or fire, get "
        "out and call {num}. " + WHERE
    ),
    "flooding_or_ceiling_leak": (
        "Please stay clear of any water near outlets, cords or the electrical panel. "
        + WHERE
    ),
    "sewage_backup": (
        "Please stop using the water, and keep children and pets away from it. " + WHERE
    ),
    "no_heat_freezing": (
        "I'm sorry, that's urgent in this cold. If anyone is unwell from the cold, call {num}. "
        + WHERE
    ),
    "break_in": (
        "If you think someone is still inside, or you feel unsafe, please get somewhere safe "
        "and call {num} now. " + WHERE
    ),
    "cannot_lock_unit": "If you feel unsafe or think someone is inside, call {num}. "
    + WHERE,
    "person_trapped": "If anyone is hurt or in danger, call {num} now. Which building is it?",
}
SAFETY_STEP = {
    "gas_smell": (
        "Stay outside, don't switch anything on or off, and don't go back in until the gas "
        "company or fire department says it's safe."
    ),
    "carbon_monoxide_alarm": (
        "Keep everyone outside and don't go back in until the fire department says it's safe."
    ),
    "fire_or_smoke": (
        "Keep everyone outside and don't go back in until the fire department says it's safe."
    ),
    "sparking_or_burning": "Don't touch it, and if there's smoke or fire, get out and call {num}.",
    "flooding_or_ceiling_leak": "Stay clear of any water near outlets, cords or the panel.",
    "sewage_backup": "Please don't use the water, and keep children and pets away from it.",
    "no_heat_freezing": "If anyone is unwell from the cold, call {num}.",
    "break_in": "If you feel unsafe, get somewhere safe and call {num}.",
    "cannot_lock_unit": "If you feel unsafe, call {num}.",
    "person_trapped": "If anyone is hurt or in danger, call {num} now.",
}


def say(conv, table: dict, kind: str) -> str:
    """A safety line with the business's emergency number."""
    return table[kind].replace("{num}", policy.emergency_number(conv))


ON_CALL_LINE = "I'm putting you through to our on-call maintenance team now."
CANT_CONFIRM = "It's flagged as urgent for the maintenance team, but I can't confirm who will come or when."
NO_PROMISES = (
    "For the rest of the call, never say or imply that a technician was paged, is on the way, "
    "will come, call or call back, and give no response time."
)


@func_description("[UTIL] Emergency helpers, not callable directly")
def emergency(conv: Conversation):
    return "Emergency helpers module."


def new_report(kind: str) -> dict:
    return {
        "kind": kind if kind in TYPES else "flooding_or_ceiling_leak",
        "building": "",
        "unit": "",
        "on_roster": False,
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "phone_given_up": False,
        "details": "",
        "ticket": "",
        "flagged": None,
    }


def report(conv) -> dict | None:
    rep = conv.state.emergency
    return (
        {**new_report("flooding_or_ceiling_leak"), **rep}
        if isinstance(rep, dict)
        else None
    )


def save(conv, rep: dict) -> None:
    conv.state.emergency = rep


def missing(rep: dict) -> str:
    if not rep["building"]:
        return "which building they're in"
    if not rep["unit"]:
        return "which apartment, or where in the building"
    if not rep["phone"] and not rep["phone_given_up"]:
        return "the best number to reach them"
    return ""


def place(rep: dict) -> str:
    if rep["unit"] == "common area":
        return f"the common area at {rep['building']}"
    return f"{rep['building']} apartment {rep['unit']}"


def contact(rep: dict) -> str:
    if rep["phone"] and not rep["phone_from_caller_id"]:
        return idnv.spell_phone(rep["phone"])
    return ""


def report_state(conv) -> str:
    rep = report(conv) or new_report("flooding_or_ceiling_leak")
    gap = missing(rep)
    if rep["flagged"]:
        nxt = f'Flagged. If asked who is coming, when, or for anyone to call them: "{CANT_CONFIRM}"'
    elif gap:
        nxt = f"Ask for {gap}, then call flag_emergency with it."
    else:
        nxt = "Call flag_emergency now."
    number = (
        "the number they're calling from"
        if rep["phone_from_caller_id"]
        else (contact(rep) or ("not taken" if rep["phone_given_up"] else "not given"))
    )
    lines = [
        f"Task: emergency ({rep['kind'].replace('_', ' ')})",
        "Building: " + (rep["building"] or "not given"),
        "Apartment: " + (rep["unit"] or "not given"),
        "Number: " + number,
        "Flagged: " + (f"yes, {rep['ticket']}" if rep["flagged"] else "not yet"),
    ]
    return confirm.call_state(lines, nxt)


def already_flagged(conv, rep: dict) -> str:
    return (
        f"ALREADY FLAGGED: don't flag it again. Say: \"{CANT_CONFIRM} "
        f'{say(conv, SAFETY_STEP, rep["kind"])}" {NO_PROMISES}'
    )


def start(conv, kind: str, carry: dict | None = None):
    """Open an emergency report and enter the flow; the first reply starts with the safety
    step, given word for word so nothing comes before it."""
    rep = report(conv)
    if rep and rep["flagged"]:
        conv.goto_flow("emergency")
        return already_flagged(conv, rep)
    rep = new_report(kind)
    if carry:
        for key in ("building", "unit", "name", "phone", "phone_from_caller_id"):
            if carry.get(key) not in (None, ""):
                rep[key] = carry[key]
        rep["on_roster"] = bool(carry.get("location_ok"))
        rep["details"] = carry.get("summary") or ""
    save(conv, rep)
    conv.write_metric("PRIMARY_INTENT", "EMERGENCY")
    conv.goto_flow("emergency")
    follow = (
        "Ask nothing else until they say everyone is outside; then ask which building and "
        "apartment, and call flag_emergency with it."
        if rep["kind"] in GET_OUT_TYPES
        else "Next, ask for what the NEXT line says, and call flag_emergency with each answer."
    )
    return (
        "SAFETY STEP FIRST: your reply starts with it, before any other words. Say: "
        f'"{say(conv, FIRST_REPLY, rep["kind"])}" {follow} {NO_PROMISES}\n\n{report_state(conv)}'
    )
