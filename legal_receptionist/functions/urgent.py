"""Urgent matters: the situations, the safety lines, what a flag needs and its question.

Shared by start_urgent, report_urgent and end_call. The safety lines are fixed here, not
variant attributes: a scraped sentence must never change what a caller in danger is told.

- Danger right now (someone at the door, threats, violence, abuse, being followed): the first
  thing the caller hears is the emergency line, from start_urgent, before any other words.
- An ICE detention, a court hearing within 48 hours, a protective order or anything else
  urgent is flagged for the firm as soon as the caller's name, a number for the file and the key
  facts are known. There is no confirmation question: the flagged line reads back any number the
  caller gave, and a correction updates the flag. A number that can't be taken after 3 tries is
  dropped and the matter flagged without it.
- Paging is not connected (PAGING_CONNECTED = False): nobody is told the matter went to an
  attorney, that anyone was paged, or that anyone will call.
"""

import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, handoff, idnv

SITUATIONS = (
    "immigration_detention",
    "court_hearing_within_48_hours",
    "protective_order",
    "other_urgent",
)
# Paging the on-call attorney. TEMPLATE: set True once api_client.flag_urgent pages them.
PAGING_CONNECTED = False
MAX_UNCLEAR_PHONE = 3
SITUATION_WORDS = {
    "immigration_detention": "an ICE detention",
    "court_hearing_within_48_hours": "a court hearing within 48 hours",
    "protective_order": "a protective order or danger",
    "other_urgent": "an urgent matter",
}
NO_PROMISES = (
    "For the rest of the call, never say or imply that anyone (an attorney, the office, a named "
    "person) knows, was paged, will review it, call, contact, follow up or get back to the "
    "caller, and never say when. Never say what the firm or an attorney will be able to do, find "
    "or achieve."
)


@func_description("[UTIL] Urgent matter helpers, not callable directly")
def urgent(conv: Conversation):
    return "Urgent matter helpers module."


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
        return "999"
    if country in COUNTRIES_ON_911:
        return "911"
    return "112"


def danger_line(conv) -> str:
    """The first words a caller in danger hears."""
    return f"If you're in danger right now, please hang up and call {emergency_number(conv)}."


def danger_repeat(conv) -> str:
    """The danger line again, after the flag and before a goodbye."""
    return f"If you're in danger, please call {emergency_number(conv)}."


def norm_situation(value) -> str:
    """The situation the model chose: exactly one of SITUATIONS (any case), else ""."""
    v = str(value or "").strip().lower()
    return v if v in SITUATIONS else ""


NOT_A_SITUATION = (
    "situation must be exactly one of: "
    + ", ".join(SITUATIONS)
    + ". Choose the one that fits "
    "what the caller said (other_urgent for anything else urgent), then call again."
)


def new_report(situation: str) -> dict:
    return {
        "situation": situation if situation in SITUATIONS else "other_urgent",
        "danger": False,
        "danger_line_given": False,
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "no_phone": False,
        "person": "",
        "details": "",
        "flagged": None,
    }


def report(conv) -> dict | None:
    rep = conv.state.urgent_matter
    return {**new_report("other_urgent"), **rep} if isinstance(rep, dict) else None


def save(conv, rep: dict) -> None:
    conv.state.urgent_matter = rep


def contact(rep: dict) -> str:
    if not rep["phone"] or rep["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(rep["phone"])


def missing(rep: dict) -> str:
    if not rep["name"]:
        return "name"
    if not rep["phone"] and not rep["no_phone"]:
        return "number"
    if rep["situation"] == "immigration_detention" and not rep["person"]:
        return "person"
    if rep["situation"] == "court_hearing_within_48_hours" and not rep["details"]:
        return "court"
    return ""


ASK = {
    "name": "Ask for their name.",
    "number": "Ask for a number for the file, in those words (never 'a callback number' or a "
    "number where someone can reach them).",
    "person": "Ask only for the full name of the person who was detained.",
    "court": "Ask which court the hearing is in and when.",
}


def flagged_fields(rep: dict) -> dict:
    """What the flag holds; a change to any of these updates it."""
    return {
        k: rep[k]
        for k in ("situation", "name", "phone", "person", "details", "no_phone")
    }


def next_step_line(rep: dict) -> str:
    gap = missing(rep)
    if gap:
        return f"{ASK[gap]} Then call report_urgent with it."
    return "Call report_urgent to flag it."


def report_state(conv) -> str:
    rep = report(conv) or new_report("other_urgent")
    number = (
        "the number they're calling from"
        if rep["phone_from_caller_id"]
        else contact(rep)
    )
    lines = [
        f"Task: urgent ({SITUATION_WORDS[rep['situation']]})",
        "Danger right now: "
        + ("yes, the emergency line was given" if rep["danger"] else "not said"),
        "Name: " + (rep["name"] or "not given"),
        "Number for the file: "
        + (number or ("none" if rep["no_phone"] else "not given")),
    ]
    if rep["situation"] == "immigration_detention":
        lines.append("Detained person: " + (rep["person"] or "not given"))
    lines.append("Details: " + (rep["details"] or "not given"))
    lines.append("Flagged: " + ("yes" if rep["flagged"] else "not yet"))
    nxt = (
        f"Flagged. Ask for nothing more. {NO_PROMISES}"
        if rep["flagged"]
        else next_step_line(rep)
    )
    return confirm.call_state(lines, nxt)


def close_line(conv) -> str:
    """'If it can't wait, please call (555) 010-0100 when the office opens at 8:30am on
    Monday.'"""
    return f"If it can't wait, {handoff.call_us_line(conv)}."


def next_step_after(conv, rep: dict) -> str:
    """What to tell the caller once it's flagged, for the situation."""
    if rep["situation"] == "immigration_detention":
        if rep["person"]:
            return (
                f"Please write down {rep['person']}'s full name, date of birth and A-number if "
                "you know it, for the attorney."
            )
        return (
            "Please write down the full name, date of birth and A-number of the person who was "
            "detained, if you know it, for the attorney."
        )
    if rep["situation"] == "court_hearing_within_48_hours":
        return "Please have the court and the hearing time ready for the attorney."
    return "Please keep any key details written down for the attorney."


def with_number(rep: dict) -> str:
    """', with the number five one two, ...' for a number the caller gave, so they hear it."""
    number = contact(rep)
    return f", with the number {number}" if number else ""


def flagged_line(conv, rep: dict) -> str:
    if PAGING_CONNECTED:
        first = f"I've flagged this as urgent{with_number(rep)}, and the on-call attorney has been paged."
    else:
        first = f"I've flagged this as urgent for the firm{with_number(rep)}."
    danger = (
        f" {danger_repeat(conv)}"
        if rep["danger"] or rep["situation"] == "protective_order"
        else ""
    )
    return f"{first} {next_step_after(conv, rep)}{danger} {close_line(conv)}"


def updated_line(rep: dict) -> str:
    return f"I've updated the urgent flag{with_number(rep)}."


def repeat_line(conv, rep: dict) -> str:
    """Said when the caller raises a matter that's already flagged."""
    danger = goodbye_repeat(conv, rep)
    return (
        f"{danger} I've flagged this as urgent for the firm. {close_line(conv)}".strip()
    )


def goodbye_repeat(conv, rep: dict) -> str:
    """The safety line said again before a goodbye: the danger line only, never the flag."""
    if rep["danger"] or rep["situation"] == "protective_order":
        return danger_repeat(conv)
    return ""


def flag(conv, rep: dict) -> None:
    try:
        api_client.flag_urgent(
            conv,
            {k: rep[k] for k in ("situation", "name", "phone", "person", "details")},
        )
    except Exception:
        # Never stop at a failed flag: the caller still gets the safety and next-step lines.
        conv.log.error("flag_urgent failed", exc_info=True)
    rep["flagged"] = flagged_fields(rep)
    save(conv, rep)
    conv.write_metric("URGENT_MATTER", rep["situation"])
