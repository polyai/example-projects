"""The company's prices and policies, read from the `policy_*` variant attributes.

Every phone range is worked out from these and nothing else: a blank or unreadable rate means
no phone range for that move (the caller is offered a survey instead), never a guessed
price. The onboarding scrape never writes `policy_*`; the business confirms each default
listed in context/CONTEXT.MD and changes it in Studio.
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
EMERGENCY_NUMBER = "112"  # the EU and everywhere else
# Hourly rate by crew size, and the attribute that holds it.
RATE_ATTRIBUTES = {2: "policy_rate_2_movers", 3: "policy_rate_3_movers"}
# Items with a fixed fee on top of the hourly price, and the attribute that holds the fee.
ITEM_FEE_ATTRIBUTES = {
    "upright_piano": "policy_piano_fee",
    "safe": "policy_safe_fee",
    "pool_table": "policy_pool_table_fee",
}


@func_description("[UTIL] Price and policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Price and policy helpers module."


def text(conv, name: str) -> str:
    """A variant attribute as text, or "" when it is missing or blank."""
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


def money(conv, name: str) -> int | None:
    """A dollar amount ("$140", "140", "1,150") as whole dollars; None when blank or unreadable
    (unreadable is logged)."""
    raw = text(conv, name)
    if not raw:
        return None
    found = re.fullmatch(
        r"\$?\s*(\d{1,3}(?:,\d{3})*|\d+)(?:\.00)?", raw.replace(" ", "")
    )
    if not found:
        conv.log.warning(
            "Unreadable price attribute; no phone range", attribute=name, value=raw
        )
        return None
    return int(found.group(1).replace(",", ""))


def hourly_rate(conv, movers: int) -> int | None:
    name = RATE_ATTRIBUTES.get(movers)
    return money(conv, name) if name else None


def travel_fee(conv) -> int:
    return money(conv, "policy_travel_fee") or 0


def stair_fee(conv) -> int:
    return money(conv, "policy_stair_fee") or 0


def item_fee(conv, item: str) -> int | None:
    """The fixed fee for a special item, or None when the item is priced at a survey."""
    name = ITEM_FEE_ATTRIBUTES.get(item)
    return money(conv, name) if name else None


def local_area(conv) -> list[str]:
    """The towns counted as local, normalised; [] when blank (every move then counts as
    local)."""
    raw = text(conv, "policy_local_area")
    return [t for t in (norm_place(p) for p in re.split(r"[,;\n]", raw)) if t]


def norm_place(value) -> str:
    place = " ".join(
        str(value or "").lower().replace(",", " ").replace(".", " ").split()
    )
    return re.sub(r"\bst\b", "saint", place)


DAY_NAMES = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def _day(word: str) -> int | None:
    """The weekday one word names ("Mon", "Tues", "Saturdays"); None for anything else."""
    word = word.strip().lower().rstrip(".")
    for form in (word, word.removesuffix("s")):
        for i, name in enumerate(DAY_NAMES):
            if len(form) >= 3 and name.startswith(form):
                return i
    return None


def move_days(conv) -> set[int]:
    """The weekdays moves run on (Monday = 0), from policy_move_days: day names one per line or
    separated by commas, "and", "&" or "/", or a range ("Monday to Saturday", "Mon-Sat").
    Blank, or anything that doesn't read (logged): every day."""
    raw = text(conv, "policy_move_days")
    every = set(range(7))
    if not raw:
        return every
    days: set[int] = set()
    for part in re.split(r"[,;/&\n]|\band\b", raw):
        part = part.strip()
        if not part:
            continue
        ends = re.split(r"\s*(?:-|–|\bto\b|\bthrough\b|\bthru\b)\s*", part)
        found = [_day(e) for e in ends if e.strip()]
        if not found or None in found or len(found) > 2:
            conv.log.warning("Unreadable move days; every day counts", value=raw[:80])
            return every
        first, last = found[0], found[-1]
        days |= {(first + i) % 7 for i in range((last - first) % 7 + 1)}
    return days or every


def damage_claims(conv) -> str:
    """How damage claims work, as a spoken sentence; "" when blank (nothing is said)."""
    return text(conv, "policy_damage_claims")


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
