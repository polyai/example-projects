"""Urgent reports: the safety steps, the flagged line and the report's state.

Shared by start_urgent, report_urgent and end_call. The safety steps are fixed here, not
variant attributes: a scraped sentence must never change what a caller whose child drank a
cleaning product is told. Where the business's timezone is in the US or Canada the agent gives the US Poison Control line; every agent gives the
emergency number (policy_emergency_number; blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise).
"""

import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, idnv

EXPOSURES = ("swallowed", "fumes", "pet", "injury")
KINDS = EXPOSURES + ("damage", "missing_item", "no_show")
# Texting the owner's urgent-alert mobile. TEMPLATE: set True once api_client.flag_urgent
# sends the text.
ALERTS_CONNECTED = False
MAX_UNCLEAR_PHONE = 3

US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER = "112"  # the EU and everywhere else

# Where 911 is the emergency number (US and Canada). {emergency} is the emergency number.
SAFETY = {
    "swallowed": (
        "Please call Poison Control at 1-800-222-1222 now, or {emergency} if they have trouble "
        "breathing, are very drowsy or have a seizure."
    ),
    "fumes": (
        "Please get everyone into fresh air and open the windows, then call Poison Control at "
        "1-800-222-1222 if anyone feels unwell."
    ),
    "pet": "Please call your vet or an emergency vet now.",
    "injury": "If anyone is hurt, please call {emergency} now.",
}
# Said again with the flagged line and the goodbye, so the safety step is the last thing heard.
REPEAT = {
    "swallowed": "Please call Poison Control at 1-800-222-1222 now.",
    "fumes": (
        "Please get into fresh air, and call Poison Control at 1-800-222-1222 if anyone feels "
        "unwell."
    ),
    "pet": "Please call your vet now.",
    "injury": "If anyone is hurt, please call {emergency}.",
}
# Outside the US the Poison Control line doesn't work: a swallowed product is an emergency
# call, and the fumes step is fresh air alone.
SAFETY_ELSEWHERE = {
    **SAFETY,
    "swallowed": "Please call {emergency} now.",
    "fumes": "Please get everyone into fresh air and open the windows.",
}
REPEAT_ELSEWHERE = {
    **REPEAT,
    "swallowed": "Please call {emergency} now.",
    "fumes": "Please get into fresh air.",
}
KIND_WORDS = {
    "swallowed": "a cleaning product exposure",
    "fumes": "strong cleaning fumes",
    "pet": "a pet exposure",
    "injury": "an injury",
    "damage": "damage to your home",
    "missing_item": "something missing",
    "no_show": "a crew that hasn't arrived",
}
NO_PROMISES = (
    "For the rest of the call, never say or imply that anyone (the owner, our team, a crew) "
    "knows, will call, call back, follow up or come, or is on the way."
)


@func_description("[UTIL] Urgent report helpers, not callable directly")
def safety(conv: Conversation):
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


def is_us(conv) -> bool:
    """The US script (Poison Control, 988): the variant's timezone is in the US, its
    territories or Canada, all of which are in COUNTRIES_ON_911, so the number given with it is
    911 too."""
    return site_country(conv) in ("US", "CA", *US_TERRITORIES)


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


def safety_step(conv, kind: str) -> str:
    """The safety step for an exposure or injury; '' for anything else."""
    steps = SAFETY if is_us(conv) else SAFETY_ELSEWHERE
    return steps.get(kind, "").format(emergency=emergency_number(conv))


def repeat_step(conv, kind: str) -> str:
    """The safety step said again last; '' for anything else."""
    steps = REPEAT if is_us(conv) else REPEAT_ELSEWHERE
    return steps.get(kind, "").format(emergency=emergency_number(conv))


def norm_kind(value) -> str:
    """The kind when it is exactly one of KINDS (any case); "" otherwise."""
    v = str(value or "").strip().lower()
    return v if v in KINDS else ""
    if "hurt" in v or "injur" in v:
        return "injury"
    if "miss" in v or "stolen" in v:
        return "missing_item"
    if "show" in v or "arriv" in v or "late" in v:
        return "no_show"
    if "damag" in v or "broke" in v:
        return "damage"
    return "swallowed"


def new_report(kind: str) -> dict:
    return {
        "kind": kind if kind in KINDS else "swallowed",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "phone_given_up": False,
        "details": "",
        "flagged": None,
    }


def report(conv) -> dict | None:
    rep = conv.state.urgent_report
    return dict(rep) if isinstance(rep, dict) else None


def save(conv, rep: dict) -> None:
    conv.state.urgent_report = rep


def missing(rep: dict) -> str:
    if not rep["phone"] and not rep["phone_given_up"]:
        return "the best number to reach them"
    if not rep["name"] and rep["kind"] not in EXPOSURES:
        return "their name"
    return ""


def team(conv) -> str:
    name = dates.attr(conv, "site_name")
    return f"the {name} team" if name else "our team"


def flag(conv, rep: dict) -> None:
    try:
        api_client.flag_urgent(
            conv, {k: rep[k] for k in ("kind", "name", "phone", "details")}
        )
    except Exception:
        # Never stop at a failed flag: the caller still gets the safety step.
        conv.log.error("flag_urgent failed", exc_info=True)
    rep["flagged"] = {k: rep[k] for k in ("name", "phone")}
    save(conv, rep)
    conv.write_metric("URGENT_FLAGGED", rep["kind"])


def flagged_line(conv, rep: dict, updated: bool = False, repeat: bool = True) -> str:
    said = (
        "I've updated your urgent flag"
        if updated
        else f"I've flagged this as urgent for {team(conv)}"
    )
    if rep["phone"] and not rep["phone_from_caller_id"]:
        said += f", with the number {idnv.spell_phone(rep['phone'])}"
    if ALERTS_CONNECTED:
        said += ", and the owner has been sent an alert."
    else:
        said += ", but alerts aren't connected yet, so no one has been told."
    again = repeat_step(conv, rep["kind"]) if repeat else ""
    return f"{said} {again}".strip()


def report_state(conv) -> str:
    rep = report(conv) or new_report("swallowed")
    gap = missing(rep)
    if rep["flagged"]:
        nxt = (
            "Flagged. Answer follow-ups only with what is true, then ask if there's anything else. "
            + NO_PROMISES
        )
    elif gap:
        nxt = f"Ask for {gap}, then call report_urgent with it."
    else:
        nxt = "Call report_urgent now."
    contact = (
        "the number they're calling from"
        if rep["phone_from_caller_id"]
        else (rep["phone"] and idnv.spell_phone(rep["phone"])) or "not given"
    )
    lines = [
        f"Task: urgent report ({KIND_WORDS[rep['kind']]})",
        "Safety step: " + (safety_step(conv, rep["kind"]) or "none"),
        "Name: " + (rep["name"] or "not given"),
        "Number: " + contact,
        "Flagged: " + ("yes" if rep["flagged"] else "not yet"),
    ]
    return confirm.call_state(lines, nxt)
