"""The store's policies: `policy_*` variant attributes, read in code only.

Each ships with a template default for the business to confirm and change in Studio (the
onboarding scrape never writes policy_*). A blank or unreadable value uses the default below and
never reaches a prompt as a raw attribute.
"""

import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>

DEFAULT_MAX_HOLD_QUANTITY = 10
DEFAULT_HOLD_DAYS = 1


@func_description("[UTIL] Store policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Store policy helpers module."


def text(conv, name: str) -> str:
    value = getattr(conv.variant, name, "") if conv.variant else ""
    value = str(value or "").strip()
    return "" if value.lower() in ("na", "n/a", "none", "-", "null") else value


def _whole_number(conv, name: str, default: int, low: int, high: int) -> int:
    raw = text(conv, name)
    if not raw:
        return default
    try:
        number = int(float(raw.split()[0]))
    except (ValueError, IndexError):
        conv.log.warning("Unreadable policy, using the default", policy=name, value=raw)
        return default
    if not low <= number <= high:
        conv.log.warning(
            "Policy out of range, using the default", policy=name, value=raw
        )
        return default
    return number


def max_hold_quantity(conv) -> int:
    """The most of one item a caller can hold (policy_max_hold_quantity, blank: 10)."""
    return _whole_number(
        conv, "policy_max_hold_quantity", DEFAULT_MAX_HOLD_QUANTITY, 1, 999
    )


def hold_days(conv) -> int:
    """How many open days a hold lasts: until closing on the Nth day the store is open after
    today (policy_hold_days, blank: 1)."""
    return _whole_number(conv, "policy_hold_days", DEFAULT_HOLD_DAYS, 1, 14)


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
