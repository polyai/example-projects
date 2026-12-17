"""The property manager's policies, read from `policy_*` variant attributes.

Each is a template default for the business to confirm in Studio (onboarding never scrapes
them; context/CONTEXT.MD lists them). Every value is read here, never typed into a prompt. A
value the code can't read logs a warning and uses the default; a blank means no such rule,
except where noted.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo
from datetime import date

from _gen import *  # <AUTO GENERATED>

US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER_ELSEWHERE = "112"  # the EU and everywhere else
DEFAULT_MOVE_IN_HOLD_DAYS = 60
DEFAULT_TOUR_HORIZON_DAYS = 14
DEFAULT_NO_HEAT_BELOW_F = 64
MONTHS = [
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
]  # fmt: skip
UNITS = {"hour": "hours", "hours": "hours", "business day": "business_days",
         "business days": "business_days", "day": "days", "days": "days"}  # fmt: skip


@func_description("[UTIL] Property policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Property policy helpers module."


def text(conv, name: str) -> str:
    """A variant attribute as text, or "" when it is missing or blank."""
    variant = conv.variant
    return str(getattr(variant, name, "") or "").strip() if variant else ""


def _days(conv, name: str, default: int) -> int:
    raw = text(conv, name)
    if not raw:
        return default
    found = re.search(r"\d+", raw)
    if found and int(found.group(0)) > 0:
        return int(found.group(0))
    conv.log.warning(f"Unreadable {name}", value=raw)
    return default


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


def move_in_hold_days(conv) -> int:
    """How far ahead a home can be held for a move-in (blank: 60 days)."""
    return _days(conv, "policy_move_in_hold_days", DEFAULT_MOVE_IN_HOLD_DAYS)


def tour_horizon_days(conv) -> int:
    """How far ahead tours are booked (blank: 14 days)."""
    return _days(conv, "policy_tour_horizon_days", DEFAULT_TOUR_HORIZON_DAYS)


def say_days(days: int) -> str:
    """'two weeks' for 14, otherwise 'N days'."""
    if days % 7 == 0 and days // 7 <= 4:
        return {1: "one week", 2: "two weeks", 3: "three weeks", 4: "four weeks"}[
            days // 7
        ]
    return f"{days} days"


def response_times(conv) -> dict[str, tuple[str, int]]:
    """priority -> (unit, amount) from policy_response_times, one line per priority:
    "high: 24 hours", "medium: 3 business days", "low: 7 days". A priority with no line has no
    promised time: the agent says the team will arrange the visit."""
    out = {}
    for line in text(conv, "policy_response_times").splitlines():
        m = re.match(
            r"\s*(high|medium|low)\s*[:=-]\s*(\d+)\s*([a-z ]+?)\s*$", line.lower()
        )
        if not m or m.group(3) not in UNITS:
            if line.strip():
                conv.log.warning("Unreadable policy_response_times line", value=line)
            continue
        out[m.group(1)] = (UNITS[m.group(3)], int(m.group(2)))
    return out


def _month_day(value: str):
    m = re.match(r"\s*([a-z]+)\s+(\d{1,2})", value.lower())
    if not m or m.group(1) not in MONTHS:
        return None
    return MONTHS.index(m.group(1)) + 1, int(m.group(2))


def in_heating_season(conv, day: date) -> bool:
    """policy_heating_season, e.g. "September 15 to June 1" (inclusive, may wrap the year).
    Blank: no heating season, so no heat is never emergency priority by the calendar alone."""
    raw = text(conv, "policy_heating_season")
    if not raw:
        return False
    parts = re.split(r"\s+(?:to|until|through|-)\s+", raw, maxsplit=1)
    start, end = (
        (_month_day(parts[0]), _month_day(parts[1]))
        if len(parts) == 2
        else (None, None)
    )
    if not start or not end:
        conv.log.warning("Unreadable policy_heating_season", value=raw)
        return False
    here = (day.month, day.day)
    if start <= end:
        return start <= here <= end
    return here >= start or here <= end


def no_heat_below_f(conv) -> int:
    """Indoor temperature (F) below which no heat in the heating season is an emergency."""
    return _days(conv, "policy_no_heat_emergency_below_f", DEFAULT_NO_HEAT_BELOW_F)
