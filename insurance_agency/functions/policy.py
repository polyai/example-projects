"""The agency's policies: the policy_* variant attributes, read and parsed in one place.

Each policy ships a template default (config/variant_attributes.yaml, listed in
context/CONTEXT.MD) for the business to confirm. Values are written the way an owner types them
in Studio: "999", "14", one list item per line.

- A blank value means the agency has no such rule: every line of insurance is quoted, every state
  is served. Where "none" makes no sense (the emergency number, the callback window), blank uses
  the built-in default (the emergency number's depends on the agent's region).
- A value that doesn't parse logs a warning and uses the built-in default. Parsing never throws.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

# The built-in defaults: the same values config/variant_attributes.yaml ships.
DEFAULTS = {
    "policy_emergency_number": "",
    "policy_lines_quoted": "",
    "policy_licensed_states": "",
    "policy_callback_days_ahead": "14",
}

US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER = "112"  # the EU and everywhere else

# The lines of insurance a quote can be for. The model passes one of these keys.
LINES = {
    "auto": "car insurance",
    "home": "home insurance",
    "renters": "renters insurance",
    "life": "life insurance",
    "business": "business insurance",
    "other": "insurance",
}
# Words an owner might type in policy_lines_quoted, for each line.
_LINE_WORDS = {
    "auto": ("auto", "car", "vehicle", "motor"),
    "home": ("home", "homeowner", "house", "condo"),
    "renters": ("renter", "tenant"),
    "life": ("life", "final expense"),
    "business": ("business", "commercial"),
}

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "the District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}  # fmt: skip


@func_description("[UTIL] Agency policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Agency policy helpers module."


def raw(conv, name: str) -> str:
    """The attribute as typed, or "" when it is missing or blank."""
    variant = getattr(conv, "variant", None)
    value = getattr(variant, name, "") if variant is not None else ""
    return str(value or "").strip()


def _warn(conv, name: str, value: str) -> None:
    try:
        conv.log.warning(
            "Unreadable policy value, using the default", policy=name, value=value
        )
    except Exception:
        pass


def parse_list(text: str) -> list[str]:
    """One item per line (commas and semicolons also split)."""
    parts = re.split(r"[\n;,]", str(text or ""))
    return [p.strip() for p in parts if p.strip()]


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


def callback_days_ahead(conv) -> int:
    """How many days ahead a callback can be booked. Blank uses 14."""
    value = raw(conv, "policy_callback_days_ahead")
    if not value:
        return int(DEFAULTS["policy_callback_days_ahead"])
    found = re.search(r"\d+", value)
    if not found or not 1 <= int(found.group()) <= 60:
        _warn(conv, "policy_callback_days_ahead", value)
        return int(DEFAULTS["policy_callback_days_ahead"])
    return int(found.group())


def lines_quoted(conv) -> list[str]:
    """The line keys the agency quotes. Empty means every line (no such rule)."""
    items = parse_list(raw(conv, "policy_lines_quoted"))
    found = []
    for item in items:
        low = item.lower()
        keys = [k for k, words in _LINE_WORDS.items() if any(w in low for w in words)]
        if not keys:
            _warn(conv, "policy_lines_quoted", item)
        found += [k for k in keys if k not in found]
    return found


def quotes_line(conv, line: str) -> bool:
    quoted = lines_quoted(conv)
    return not quoted or line in quoted


def say_lines_quoted(conv) -> str:
    quoted = lines_quoted(conv)
    return say_list([LINES[k] for k in quoted]) if quoted else ""


def normalise_state(value) -> str:
    raw_value = str(value or "").strip().replace(".", "")
    if raw_value.upper() in STATE_NAMES:
        return raw_value.upper()
    plain = raw_value.lower().removeprefix("the ")
    for code, name in STATE_NAMES.items():
        if name.lower().removeprefix("the ") == plain:
            return code
    return ""


def state_name(code: str) -> str:
    return STATE_NAMES.get(code, code)


def licensed_states(conv) -> list[str]:
    """The state codes the agency is licensed in. Empty means every state (no such rule)."""
    found = []
    for item in parse_list(raw(conv, "policy_licensed_states")):
        code = normalise_state(item)
        if code:
            found.append(code)
        else:
            _warn(conv, "policy_licensed_states", item)
    return found


def say_list(values: list[str], joiner: str = "and") -> str:
    if len(values) <= 1:
        return "".join(values)
    return f"{', '.join(values[:-1])} {joiner} {values[-1]}"
