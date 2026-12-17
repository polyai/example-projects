"""The brokerage's policies and service area, read from variant attributes.

Each `policy_*` attribute is a template default for the business to confirm in Studio
(onboarding never scrapes them). `areas_served` is scrape-ready. Every value is read here,
never typed into a prompt; a value the code can't read logs a warning and uses the default.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

DEFAULT_HORIZON_DAYS = 14
US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER_ELSEWHERE = "112"  # the EU and everywhere else
NO_VALUES = ("no", "false", "n", "0", "off")


@func_description("[UTIL] Brokerage policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Brokerage policy helpers module."


def text(conv, name: str) -> str:
    """A variant attribute as text, or "" when it is missing or blank."""
    variant = conv.variant
    return str(getattr(variant, name, "") or "").strip() if variant else ""


def areas(conv) -> list[str]:
    """The cities and towns the agents cover, one per line or comma-separated. Blank means no
    area check: any city is taken as given."""
    raw = text(conv, "areas_served")
    return [a.strip() for a in re.split(r"[\n,;]+", raw) if a.strip()]


def booking_horizon_days(conv) -> int:
    """How many days ahead showings, buyer calls and valuation visits are booked."""
    raw = text(conv, "policy_booking_horizon_days")
    if not raw:
        return DEFAULT_HORIZON_DAYS
    try:
        days = int(raw)
        if days > 0:
            return days
    except ValueError:
        pass
    conv.log.warning("Unreadable policy_booking_horizon_days", value=raw)
    return DEFAULT_HORIZON_DAYS


def valuation_is_free(conv) -> bool:
    """Whether the valuation visit is described as free. Blank or "no": it isn't called free."""
    raw = text(conv, "policy_valuation_visit_free").lower()
    return bool(raw) and raw not in NO_VALUES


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


def say_horizon(conv) -> str:
    """'two weeks' for 14 days, otherwise 'N days'."""
    days = booking_horizon_days(conv)
    if days % 7 == 0:
        weeks = days // 7
        words = {1: "one week", 2: "two weeks", 3: "three weeks", 4: "four weeks"}
        return words.get(weeks, f"{weeks} weeks")
    return f"{days} days"
