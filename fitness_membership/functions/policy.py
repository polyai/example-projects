"""The gym's business rules, from the policy_* variant attributes.

Each is a template default for the business to confirm (context/CONTEXT.MD lists them);
onboarding never scrapes policy_* fields. Code reads them here, never through a prompt, and a
value the code can't read logs a warning and falls back to the template default.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

DEFAULT_FREEZE_MONTHS_PER_YEAR = 3
US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER = "112"  # the EU and everywhere else
OFF = ("", "no", "none", "n/a", "false", "off", "0")


@func_description("[UTIL] Gym policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Gym policy helpers module."


def text(conv, name: str) -> str:
    variant = getattr(conv, "variant", None)
    return str(getattr(variant, name, "") or "").strip() if variant else ""


def retention_offer_on(conv) -> bool:
    """Whether a cancelling member hears one offer first (a freeze, or Off-Peak). Off unless
    the business sets policy_retention_offer."""
    return text(conv, "policy_retention_offer").lower() not in OFF


def freeze_fee(conv) -> int:
    """Dollars a month while frozen; 0 (blank) means a freeze costs nothing."""
    raw = text(conv, "policy_freeze_fee")
    if not raw:
        return 0
    found = re.search(r"\d+", raw)
    if not found:
        conv.log.warning("Unreadable policy_freeze_fee, using no fee", value=raw)
        return 0
    return int(found.group(0))


def freeze_fee_words(conv) -> str:
    """'at 10 dollars a month', or '' when a freeze is free."""
    fee = freeze_fee(conv)
    return f"at {fee} dollars a month" if fee else ""


def freeze_months_per_year(conv) -> int:
    raw = text(conv, "policy_freeze_months_per_year")
    found = re.search(r"\d+", raw)
    if raw and not found:
        conv.log.warning(
            "Unreadable policy_freeze_months_per_year, using the default", value=raw
        )
    return int(found.group(0)) if found else DEFAULT_FREEZE_MONTHS_PER_YEAR


def first_visit(conv) -> str:
    """What a first-time visitor hears after booking a trial class; '' when blank."""
    return text(conv, "policy_first_visit")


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
