"""Problems at a home: the safety lines and the job-site report's state.

Shared by start_job_site_issue, report_job_site_issue and end_call. The safety lines are fixed
here, not variant attributes: a scraped sentence must never change what a caller with water
coming through the ceiling or a smell of gas is told. Only the emergency number comes from
policy_emergency_number ({num} below; blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise).
"""

import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv

# Most urgent first: the first reply gives every step that applies, in this order.
KINDS = (
    "injury", "gas_smell", "water_leak", "electrical", "structural", "site_unsecured", "other",
)  # fmt: skip
# Paging the project manager. TEMPLATE: set True once api_client.flag_job_site_issue pages them.
PAGING_CONNECTED = False
MAX_UNCLEAR_PHONE = 3
US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER_ELSEWHERE = "112"  # the EU and everywhere else

# The first reply, said before any question.
SAFETY_STEP = {
    "injury": "If anyone is hurt or trapped, please call {num} now.",
    "gas_smell": (
        "Please leave the home now, switch nothing on or off, and call {num} or the gas company "
        "from outside."
    ),
    "water_leak": (
        "Please stay clear of the water, the light and anything electrical, and keep away from "
        "the wet ceiling. If you can reach the main water valve safely, turn it off."
    ),
    "electrical": (
        "Please stay clear of anything electrical, and call {num} if there's smoke, fire or anyone "
        "hurt."
    ),
    "structural": "Please keep everyone away from the sagging area.",
    "site_unsecured": "Please keep everyone, especially children and pets, away from the work area.",
    "other": "Please keep everyone safe, and call {num} if anyone is hurt or in danger.",
}
# Said again after the flag, and when the call ends.
STAY_SAFE = {
    "injury": "If anyone is hurt, make sure {num} has been called.",
    "gas_smell": "Please stay out of the home until the gas company says it's safe.",
    "water_leak": (
        "Please keep clear of the water, the light and anything electrical until it's been checked."
    ),
    "electrical": "Please stay clear of anything electrical until it's been checked.",
    "structural": "Please keep everyone away from the sagging area.",
    "site_unsecured": "Please keep everyone away from the work area.",
    "other": "Please keep everyone safe, and call {num} if anyone is in danger.",
}
NOT_OURS = "I can only flag problems at homes where we're already working."
FLAGGED = "I've flagged this as urgent for our project manager"
NO_PROMISES = (
    "For the rest of the call, never say anyone was paged, or that anyone (the project manager, "
    "a crew, the emergency services, the gas company) will call, call back, contact, respond, follow up or come, or "
    "is aware or on the way. Book nothing on this call."
)
SAFETY_FIRST = "SAFETY FIRST: nothing comes before this line."


@func_description("[UTIL] Job-site report helpers, not callable directly")
def job_site(conv: Conversation):
    return "Job-site report helpers module."


def kinds_of(value) -> list[str] | None:
    """The kinds the model listed (comma-separated values from KINDS), most urgent first; None
    when any value isn't one of KINDS. Nothing listed is 'other'."""
    found = set()
    for part in str(value or "").lower().replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if part not in KINDS:
            return None
        found.add(part)
    if len(found) > 1:
        found.discard("other")
    if "water_leak" in found:
        # The water line already says to stay clear of the light and anything electrical.
        found.discard("electrical")
    return [k for k in KINDS if k in found] or ["other"]


BAD_KINDS = (
    "issue_kinds must be one or more of, separated by commas: injury, gas_smell, water_leak, "
    "electrical, structural, site_unsecured, other. Pick every one that fits what the caller "
    "said, then call start_job_site_issue again at once."
)
BAD_ACTIVE = "active_job must be 'yes', 'no' or empty. Call again with one of those."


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
    return EMERGENCY_NUMBER_ELSEWHERE


def step_line(conv, kind: str) -> str:
    return SAFETY_STEP[kind].replace("{num}", emergency_number(conv))


def stay_safe_line(conv, kind: str) -> str:
    return STAY_SAFE[kind].replace("{num}", emergency_number(conv))


def safety_step(conv, kinds: list[str]) -> str:
    return " ".join(step_line(conv, k) for k in kinds)


def stay_safe(conv, kinds: list[str]) -> str:
    lines = []
    for k in kinds:
        if stay_safe_line(conv, k) not in lines:
            lines.append(stay_safe_line(conv, k))
    return " ".join(lines)


def active_of(value) -> bool | None:
    """'yes' or 'no' as the model passed it; None for anything else."""
    text = str(value or "").strip().lower()
    return True if text == "yes" else False if text == "no" else None


def bad_active(value) -> bool:
    text = str(value or "").strip().lower()
    return not dates.blank(text) and text not in ("yes", "no")


def new_report(kinds: list[str], active: bool | None = None) -> dict:
    return {
        "kinds": list(kinds),
        "active": active,
        "name": "",
        "address": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "phone_given_up": False,
        "details": "",
        "flagged": None,
    }


def report(conv) -> dict | None:
    rep = conv.state.job_site_report
    return dict(rep) if isinstance(rep, dict) else None


def save(conv, rep: dict) -> None:
    conv.state.job_site_report = rep


def missing(rep: dict) -> str:
    if rep["active"] is None:
        return "whether it's a home where we're doing work right now"
    if not rep["name"]:
        return "their name"
    if not rep["address"]:
        return "the street address of the home"
    if not rep["phone"] and not rep["phone_given_up"]:
        return "the best number to reach them"
    return ""


def not_ours(conv, rep: dict) -> str:
    """Not one of our jobs: the safety step stands, nothing is flagged or booked."""
    return (
        f'NOT OURS: flag nothing and book nothing. Say: "{NOT_OURS} {stay_safe(conv, rep["kinds"])}" '
        "Then ask if there's anything else. If they say it is one of our jobs after all, call "
        f"report_job_site_issue with active_job='yes'. {NO_PROMISES}"
    )


def first_reply(conv, rep: dict) -> str:
    """What start_job_site_issue gives the agent to say: every safety step that applies, before
    any question."""
    step = safety_step(conv, rep["kinds"])
    if rep["active"] is False:
        return (
            f'{SAFETY_FIRST} Say: "{step} {NOT_OURS}" Then ask if there\'s anything else. Not '
            f"one of our jobs: flag nothing and book nothing. {NO_PROMISES}"
        )
    if rep["active"] is None:
        ask = "Is this at a home where we're doing work right now?"
    else:
        ask = "Once everyone's safe, can I take your name?"
    return (
        f'{SAFETY_FIRST} Say: "{step} {ask}" Then wait for the answer. If the caller isn\'t safe '
        "yet, repeat the safety step and ask nothing else. Then take whether this is one of our "
        "active jobs (if not known), their name, the street address and the best number, one at "
        f"a time, and call report_job_site_issue with each. {NO_PROMISES}"
    )


def already_flagged(line: str) -> str:
    return f'ALREADY FLAGGED: don\'t flag it again. Say: "{line}" {NO_PROMISES}'


def report_state(conv) -> str:
    rep = report(conv) or new_report(["other"])
    gap = missing(rep)
    if rep["active"] is False:
        nxt = "Not one of our jobs: flag nothing. Ask if there's anything else."
    elif rep["flagged"]:
        nxt = (
            "Flagged. Answer follow-ups only with what is true; never promise anyone will call "
            "or come. Book nothing."
        )
    elif gap:
        nxt = f"Once they're safe, ask for {gap}, then call report_job_site_issue with it."
    else:
        nxt = "Call report_job_site_issue now."
    contact = (
        "the number they're calling from"
        if rep["phone_from_caller_id"]
        else (rep["phone"] and idnv.spell_phone(rep["phone"])) or "not given"
    )
    active = {True: "yes", False: "no", None: "not known"}[rep["active"]]
    lines = [
        "Task: problem at a home ("
        + ", ".join(k.replace("_", " ") for k in rep["kinds"])
        + ")",
        "One of our active jobs: " + active,
        "Name: " + (rep["name"] or "not given"),
        "Address: " + (rep["address"] or "not given"),
        "Number: " + contact,
        "Flagged: " + ("yes" if rep["flagged"] else "not yet"),
    ]
    return confirm.call_state(lines, nxt)
