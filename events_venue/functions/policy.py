"""The venue's policies, read from variant attributes.

Each `policy_*` attribute is a template default for the business to confirm in Studio
(onboarding never scrapes them). Every value is read here, never typed into a prompt; a value
the code can't read logs a warning and uses the default.
"""

import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>

DEFAULT_MIN_NOTICE_DAYS = 14
DEFAULT_HORIZON_MONTHS = 18
DEFAULT_HOLD_DAYS = 7
US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER = "112"  # the EU and everywhere else


@func_description("[UTIL] Venue policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Venue policy helpers module."


def text(conv, name: str) -> str:
    """A variant attribute as text, or "" when it is missing or blank."""
    variant = conv.variant
    return str(getattr(variant, name, "") or "").strip() if variant else ""


def _number(conv, name: str, default: int, minimum: int = 0) -> int:
    raw = text(conv, name)
    if not raw:
        return default
    try:
        value = int(raw.split()[0])
        if value >= minimum:
            return value
    except ValueError:
        pass
    conv.log.warning(f"Unreadable {name}", value=raw)
    return default


def min_notice_days(conv) -> int:
    """How many days ahead a date must be to be checked or held on the phone."""
    return _number(conv, "policy_min_notice_days", DEFAULT_MIN_NOTICE_DAYS)


def horizon_months(conv) -> int:
    """How many months ahead the bookable calendar runs."""
    return _number(conv, "policy_booking_horizon_months", DEFAULT_HORIZON_MONTHS, 1)


def hold_days(conv) -> int:
    """How long a tentative hold lasts."""
    return _number(conv, "policy_hold_days", DEFAULT_HOLD_DAYS, 1)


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


_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 10: "ten",
          14: "fourteen", 12: "twelve", 18: "eighteen", 21: "twenty-one", 24: "twenty-four"}  # fmt: skip


def say_days(n: int) -> str:
    """'seven days', 'two weeks' for 14, 'one day'."""
    if n == 14:
        return "two weeks"
    word = _WORDS.get(n, str(n))
    return f"{word} day" if n == 1 else f"{word} days"


def say_months(n: int) -> str:
    word = _WORDS.get(n, str(n))
    return f"{word} month" if n == 1 else f"{word} months"
