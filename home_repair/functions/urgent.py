"""Urgent reports: the urgency rule, the safety lines and the report's state.

Shared by start_emergency, update_visit_request (which decides the urgency of no heat or no
cooling) and report_emergency. The safety lines are fixed here, not variant attributes: a
scraped sentence must never change what a caller with a gas leak, a sparking outlet or a burst
pipe is told. TEMPLATE: have the business's licensed technicians check them. {n} in a line is
the emergency number (emergency_number()), filled in at call time by first_line().

Kinds:
- gas_smell, co_alarm: get everyone out first; the report is taken once they're outside.
- electrical: sparks, a burning smell from wiring, a hot or buzzing panel or outlet, an exposed
  live wire: keep clear, and leave and call the emergency number if there's smoke or fire.
- flooding: a burst pipe, water spreading or coming through a ceiling, a water heater pouring
  water: shut off the main water valve if it's safe to reach.
- sewage_backup: stop using water, keep children and pets away.
- no_heat, no_cooling: only when someone at risk is home in dangerous temperatures (decide());
  the report goes back to booking the earliest window.
"""

import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>
from functions import confirm

US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER = "112"  # the EU and everywhere else

HAZARDS = ("gas_smell", "co_alarm", "electrical", "flooding", "sewage_backup")
KINDS = HAZARDS + ("no_heat", "no_cooling")
GAS_KINDS = ("gas_smell", "co_alarm")
# Paging the on-call technician. TEMPLATE: set True once api_client.flag_urgent pages someone.
PAGING_CONNECTED = False
MAX_UNCLEAR_PHONE = 3

# Urgency rule (indoor temperature, Fahrenheit): no heat below 55, or no cooling above 90,
# with a baby, someone 65 or older or someone unwell at home, is an emergency; an unknown
# temperature with such a person counts. Other no heat or no cooling is priority.
NO_HEAT_EMERGENCY_BELOW_F = 55
NO_COOLING_EMERGENCY_ABOVE_F = 90

GET_OUT = (
    "Get everyone out now, pets too. Don't switch anything on or off, and don't use lighters or "
    "matches. Call {n} or the gas company from outside, and stay out until the fire department "
    "or gas company says it's safe. If you're still inside, hang up and call back from outside."
)
CO_OUT = (
    "Get everyone out into the fresh air now, pets too, and call {n} from outside. Stay out "
    "until the fire department says it's safe. If you're still inside, hang up and call back "
    "from outside."
)
STAY_OUT = "Please stay out until the fire department or gas company says it's safe."
ELECTRICAL = (
    "Please keep everyone well away from it, and don't touch it or the panel. If you see smoke "
    "or flames, get everyone out and call {n} from outside."
)
VALVE = (
    "If you can reach it without going near water that's touching anything electrical, turn "
    "off the main water valve. Stay clear of any water near outlets, cords or the electrical "
    "panel."
)
SEWAGE = "Please stop using water, and keep children and pets away from it."
SAFETY = {
    "electrical": ELECTRICAL,
    "flooding": VALVE,
    "sewage_backup": SEWAGE,
    "no_heat": (
        "Never heat the home with an oven, stove, grill or generator. Keep everyone in the "
        "warmest room, and call {n} for anyone who seems unwell or confused."
    ),
    "no_cooling": (
        "Keep everyone in the coolest room and drinking water, and call {n} for anyone who "
        "seems unwell or confused."
    ),
}
# Said again after the flag, so the last thing the caller hears keeps them safe.
FIRST_AGAIN = {
    "electrical": "Please keep everyone away from it until it's been checked.",
    "flooding": "Please keep clear of any water near outlets, cords or the panel.",
    "sewage_backup": "Please keep avoiding the water until it's been checked.",
}
FLAGGED = "I've flagged your call as urgent for our team."
FOLLOW_UP = {
    "gas": (
        "Your call is flagged as urgent for our team. Please stay outside until the fire "
        "department or gas company tells you it's safe."
    ),
    "other": "Your call is flagged as urgent for our team.",
}
NO_PROMISES = (
    "For the rest of the call, never say anyone was paged, or that anyone (our team, a "
    "technician, the fire department, the gas company, emergency services) will call, call back, contact, "
    "follow up or come, or is aware or on the way."
)


@func_description("[UTIL] Urgent report helpers, not callable directly")
def urgent(conv: Conversation):
    return "Urgent report helpers module."


UK_COUNTRIES = ("GB", "GG", "JE", "IM")
US_TERRITORIES = ("PR", "VI", "GU", "MP", "AS")
# Where 911 is the emergency number (Wikipedia, "List of emergency telephone numbers"): the US,
# its territories and Canada; the other NANP members that use it (not Jamaica, Barbados,
# Trinidad and Tobago or Dominica); Mexico, Central and South America; the Dutch Caribbean;
# the Philippines, Palau, Micronesia and Fiji; Jordan and Liberia.
COUNTRIES_ON_911 = (
    *("US", "CA", *US_TERRITORIES),
    *(
        "AG",
        "AI",
        "BM",
        "BS",
        "DO",
        "GD",
        "KN",
        "KY",
        "LC",
        "MS",
        "SX",
        "TC",
        "VC",
        "VG",
    ),
    *("MX", "BZ", "CR", "SV", "HN", "PA", "EC", "PY", "UY"),
    *("AW", "BQ", "CW", "PH", "PW", "FM", "FJ", "JO", "LR"),
)


def _read_zone_countries(files) -> dict[str, str]:
    countries = {}
    for line in (files / "zone.tab").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            country, _coordinates, zone = line.split("\t")[:3]
            countries[zone] = country
    try:
        links = (files / "tzdata.zi").read_text(encoding="utf-8").splitlines()
    except OSError:
        links = []  # a system zoneinfo may ship without tzdata.zi: no alias names then
    for line in links:
        if line.startswith("L "):
            _, zone, alias = line.split()
            # A name zone.tab lists keeps its own country: Europe/Jersey links to London but is JE.
            if zone in countries:
                countries.setdefault(alias, countries[zone])
    return countries


@functools.cache
def _loaded_zone_countries() -> dict[str, str]:
    """ISO 3166 code of each tz database zone name, alias names included, as Restaurant reads
    it: from the tzdata package, else the system's zoneinfo. Zones with no country (UTC) are
    left out. Raises LookupError when neither can be read, which functools.cache doesn't keep,
    so a later call tries again."""
    sources = [lambda: importlib.resources.files("tzdata.zoneinfo")]
    sources += [lambda path=path: pathlib.Path(path) for path in zoneinfo.TZPATH]
    for source in sources:
        # Broad on purpose: a missing or unreadable table must never stop a safety line.
        try:
            return _read_zone_countries(source())
        except Exception:
            continue
    raise LookupError("no readable zone table")


_ZONE_TABLE_WARNED = []


def _zone_countries() -> dict[str, str]:
    """The zone table, or {} when it can't be read (every number then falls back to 112),
    logged once per process."""
    try:
        return _loaded_zone_countries()
    except LookupError:
        if not _ZONE_TABLE_WARNED:
            _ZONE_TABLE_WARNED.append(True)
            logging.getLogger(__name__).warning(
                "No readable timezone country table; emergency numbers fall back to 112"
            )
        return {}


def site_country(conv) -> str | None:
    """The country of the variant's timezone; None when it is blank or has no country."""
    variant = getattr(conv, "variant", None)
    zone = getattr(variant, "timezone", "") if variant else ""
    return _zone_countries().get(zone.strip()) if isinstance(zone, str) else None


def emergency_number(conv) -> str:
    """policy_emergency_number when it has a digit; otherwise the site's timezone decides: 999
    in the UK and the Crown dependencies, 911 in COUNTRIES_ON_911 (the US, its territories,
    Canada and the others that use it), and 112 anywhere else, including a blank timezone or
    one with no country."""
    variant = getattr(conv, "variant", None)
    value = (
        str(getattr(variant, "policy_emergency_number", "") or "").strip()
        if variant
        else ""
    )
    if any(c.isdigit() for c in value):
        return value
    country = site_country(conv)
    if country in UK_COUNTRIES:
        return UK_EMERGENCY_NUMBER
    if country in COUNTRIES_ON_911:
        return US_EMERGENCY_NUMBER
    return EMERGENCY_NUMBER


def kind_of(value) -> str:
    """The kind the model passed if it is one of KINDS (any case), else ""."""
    text = str(value or "").strip().lower()
    return text if text in KINDS else ""


def decide(need: str, temp_f, at_risk) -> str:
    """'emergency', 'priority' or 'standard'; '' while the temperature or who is home is
    still to be asked. temp_f is an int, 'unknown', or None (not asked yet)."""
    if need not in ("no_heat", "no_cooling"):
        return "standard"
    if temp_f is None or at_risk is None:
        return ""
    if not at_risk:
        return "priority"
    if temp_f == "unknown":
        return "emergency"
    if need == "no_heat" and temp_f < NO_HEAT_EMERGENCY_BELOW_F:
        return "emergency"
    if need == "no_cooling" and temp_f > NO_COOLING_EMERGENCY_ABOVE_F:
        return "emergency"
    return "priority"


def new_report(kind: str) -> dict:
    return {
        "kind": kind if kind in KINDS else "gas_smell",
        "name": "",
        "address": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "phone_given_up": False,
        "details": "",
        "zip": "",
        "flagged": None,
    }


def report(conv) -> dict | None:
    rep = conv.state.urgent_report
    return dict(rep) if isinstance(rep, dict) else None


def save(conv, rep: dict) -> None:
    conv.state.urgent_report = rep


def missing(rep: dict) -> str:
    if not rep["name"]:
        return "their name"
    if not rep["address"]:
        return "the street address of the home"
    if not rep["phone"] and not rep["phone_given_up"]:
        return "the best number to reach them"
    return ""


def first_line(conv, kind: str) -> str:
    """The safety step said first, before any question, with this agent's emergency number."""
    if kind == "co_alarm":
        line = CO_OUT
    elif kind == "gas_smell":
        line = GET_OUT
    else:
        line = SAFETY[kind]
    return line.format(n=emergency_number(conv))


def first_reply(conv, kind: str) -> str:
    """What start_emergency tells the model to say first (no heat or no cooling, from the
    booking: the tool's return is an instruction)."""
    if kind in GAS_KINDS:
        return (
            f'Say only the get-out step this turn, word for word: "{first_line(conv, kind)}" '
            "Ask no question this turn. Once they say everyone is outside, ask for their name, "
            "street address and best number, and call report_emergency with them."
        )
    return (
        f'Say this safety step first, word for word: "{first_line(conv, kind)}" Then ask for their '
        "name, street address and best number, and call report_emergency with them."
    )


def report_state(conv) -> str:
    rep = report(conv) or new_report("gas_smell")
    gap = missing(rep)
    nxt = (
        f"Ask for {gap}, then call report_emergency with it."
        if gap and not rep["flagged"]
        else "Flagged. Answer follow-ups only with what is true; never promise anyone will call "
        "or come."
        if rep["flagged"]
        else "Call report_emergency now."
    )
    contact = (
        "the number they're calling from"
        if rep["phone_from_caller_id"]
        else (rep["phone"] and " ".join(rep["phone"])) or "not given"
    )
    lines = [
        f"Task: urgent report ({rep['kind'].replace('_', ' ')})",
        "Name: " + (rep["name"] or "not given"),
        "Address: " + (rep["address"] or "not given"),
        "Number: " + contact,
        "Flagged: " + ("yes" if rep["flagged"] else "not yet"),
    ]
    return confirm.call_state(lines, nxt)
