"""The hotel's policies: `policy_*` variant attributes, each with a template default.

Every policy is read here, in code, and never typed into a prompt. A blank attribute uses the
template default below; a value the code can't read logs a warning and uses the default too.
Two have no default: blank means the hotel has no such rule (no weekend limit on late checkout,
no amount named for a late cancellation).
The defaults are listed in context/CONTEXT.MD for the business to confirm: onboarding never
scrapes policy_* fields.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

DEFAULTS = {
    "policy_check_in_time": "16:00",
    "policy_checkout_time": "11:00",
    "policy_late_checkout_free_until": "12:00",
    "policy_late_checkout_latest": "14:00",
    "policy_late_checkout_fee": "$40",
    "policy_cancellation_notice_hours": "48",
    "policy_late_cancellation_fee": "",
    "policy_weekend_late_checkout_latest": "",
    "policy_emergency_number": "",
}


@func_description("[UTIL] Hotel policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Hotel policy helpers module."


def text(conv, name: str) -> str:
    """The attribute as set on the variant, stripped ('' when blank or missing)."""
    variant = getattr(conv, "variant", None)
    return str(getattr(variant, name, "") or "").strip() if variant else ""


def _default(conv, name: str, value: str) -> str:
    conv.log.warning(
        "Unreadable policy attribute, using the default", attribute=name, value=value
    )
    return DEFAULTS[name]


def _clock(value: str) -> str:
    """'16:00', '4pm', '4:30 pm', 'noon' -> 'HH:MM'; '' if not a time."""
    t = str(value or "").strip().lower().replace(".", "")
    if t in ("noon", "midday", "12 noon"):
        return "12:00"
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        return ""
    hour, minute, period = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if period == "pm" and hour < 12:
        hour += 12
    if period == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return ""
    return f"{hour:02d}:{minute:02d}"


def clock(conv, name: str) -> str:
    """A time policy as 'HH:MM'."""
    value = text(conv, name)
    if not value:
        return DEFAULTS[name]
    return _clock(value) or _clock(_default(conv, name, value))


def whole_number(conv, name: str) -> int:
    """A count policy ('48', '48 hours', '$40') as a whole number."""
    value = text(conv, name) or DEFAULTS[name]
    m = re.search(r"\d+", value)
    if not m:
        m = re.search(r"\d+", _default(conv, name, value))
    return int(m.group(0))


def check_in_time(conv) -> str:
    return clock(conv, "policy_check_in_time")


def checkout_time(conv) -> str:
    return clock(conv, "policy_checkout_time")


def late_checkout_free_until(conv) -> str:
    return clock(conv, "policy_late_checkout_free_until")


def late_checkout_latest(conv) -> str:
    return clock(conv, "policy_late_checkout_latest")


def late_checkout_fee(conv) -> int:
    """The amount on the room for a checkout after the free time, up to the latest."""
    return whole_number(conv, "policy_late_checkout_fee")


def say_late_checkout_fee(conv, amount: int) -> str:
    """'$40', '£40', '€40': the amount in the currency the policy is typed in ('$' when it
    names none, or when it can't be read and the default is used)."""
    value = text(conv, "policy_late_checkout_fee")
    if not re.search(r"\d", value):
        value = DEFAULTS["policy_late_checkout_fee"]
    return f"{_currency(value)}{amount}"


def _currency(value: str) -> str:
    m = re.search(r"[£€]|pound|gbp|euro|eur", value.lower())
    if not m:
        return "$"
    return "£" if m.group(0) in ("£", "pound", "gbp") else "€"


def cancellation_notice_hours(conv) -> int:
    """Free cancellation until this many hours before check-in time on the arrival day."""
    return whole_number(conv, "policy_cancellation_notice_hours")


def weekend_late_checkout_latest(conv) -> str:
    """The latest checkout on a Saturday or Sunday, as 'HH:MM'; '' when blank (no weekend
    limit) or unreadable (logged)."""
    value = text(conv, "policy_weekend_late_checkout_latest")
    if not value:
        return ""
    at = _clock(value)
    if not at:
        conv.log.warning(
            "Unreadable policy attribute, no weekend limit",
            attribute="policy_weekend_late_checkout_latest",
            value=value,
        )
    return at


def late_cancellation_fee(conv) -> str:
    """What cancelling after the free deadline costs: 'one night' (the first night's rate),
    an amount such as '$75' or '£75', or '' when blank or unreadable (logged), so no amount is
    named."""
    value = text(conv, "policy_late_cancellation_fee")
    if not value:
        return ""
    if re.search(r"\bnights?\b", value, re.IGNORECASE):
        return "one night"
    m = re.fullmatch(
        r"([$£€]?)(\d{1,3}(?:,\d{3})*|\d+)(?:\.00)?", value.replace(" ", "")
    )
    if m:
        return f"{m.group(1) or '$'}{m.group(2)}"
    conv.log.warning(
        "Unreadable policy attribute, no amount named",
        attribute="policy_late_cancellation_fee",
        value=value,
    )
    return ""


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
