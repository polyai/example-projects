"""The company's prices and policies, read from the `policy_*` variant attributes.

Every price the agent quotes is worked out from these and nothing else: a blank or unreadable
price means no quote for that service (the caller is offered a message for the dispatch team),
never a guessed price. The onboarding scrape never writes `policy_*`; the business confirms
each default listed in context/CONTEXT.MD and changes it in Studio.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER_ELSEWHERE = "112"  # the EU and everywhere else
# The flat price for each service other than a tow, and the attribute that holds it.
SERVICE_PRICE_ATTRIBUTES = {
    "jump_start": "policy_jump_start_price",
    "lockout": "policy_lockout_price",
    "tire_change": "policy_tire_change_price",
}


@func_description("[UTIL] Price and policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Price and policy helpers module."


def text(conv, name: str) -> str:
    """A variant attribute as text, or "" when it is missing or blank."""
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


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


def money(conv, name: str) -> int | None:
    """A dollar amount ("$125", "125") as whole dollars; None when blank or unreadable
    (unreadable is logged)."""
    raw = text(conv, name)
    if not raw:
        return None
    found = re.fullmatch(r"\$?(\d{1,3}(?:,\d{3})*|\d+)(?:\.00)?", raw.replace(" ", ""))
    if not found:
        conv.log.warning(
            "Unreadable price attribute; no quote", attribute=name, value=raw
        )
        return None
    return int(found.group(1).replace(",", ""))


def number(conv, name: str) -> int | None:
    """A whole number ("5", "5 miles"); None when blank or unreadable."""
    found = re.search(r"\d+", text(conv, name))
    return int(found.group()) if found else None


def tow_base(conv) -> int | None:
    return money(conv, "policy_tow_base_price")


def tow_included_miles(conv) -> int:
    return number(conv, "policy_tow_included_miles") or 0


def tow_per_mile(conv) -> int | None:
    return money(conv, "policy_tow_per_mile")


def service_price(conv, service: str) -> int | None:
    name = SERVICE_PRICE_ATTRIBUTES.get(service)
    return money(conv, name) if name else None


def after_hours_surcharge(conv) -> int:
    return money(conv, "policy_after_hours_surcharge") or 0


# The vehicle kinds update_job's vehicle_type can name, and the words that mark each one in
# policy_vehicles_not_handled. Semi words go first: "tractor-trailer" isn't a trailer.
VEHICLE_WORDS = {
    "semi": (
        "semi",
        "semi truck",
        "big rig",
        "tractor-trailer",
        "tractor trailer",
        "18-wheeler",
    ),
    "motorcycle": ("motorcycle", "motorbike", "scooter", "moped"),
    "rv": ("rv", "motorhome", "motor home", "camper"),
    "box_truck": ("box truck", "moving truck"),
    "trailer": ("trailer",),
}


def vehicles_not_handled(conv) -> set[str]:
    """The vehicle kinds policy_vehicles_not_handled names ("motorcycles, RVs, semis"), as
    VEHICLE_WORDS keys; empty when blank (every vehicle is handled)."""
    raw = text(conv, "policy_vehicles_not_handled").lower()
    found = set()
    for kind, words in VEHICLE_WORDS.items():
        for word in words:
            pattern = rf"\b{re.escape(word)}s?\b"
            if re.search(pattern, raw):
                found.add(kind)
                raw = re.sub(pattern, " ", raw)
    return found


def tow_max_miles(conv) -> int | None:
    """The longest tow quoted by phone, in miles; None when blank or 0 (no limit)."""
    return number(conv, "policy_tow_max_miles") or None


def service_area(conv) -> list[str]:
    """The towns and cities served, as written; [] when blank (every city is served)."""
    raw = text(conv, "policy_service_area")
    return [p.strip() for p in re.split(r"[,;\n]", raw) if p.strip()]
