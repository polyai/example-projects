"""Store policies the tools enforce or quote, read from the policy_* variant attributes.

Each policy is a variant attribute with a template default (config/variant_attributes.yaml),
listed under "Defaults to confirm" in context/CONTEXT.MD. The business confirms or changes
them in Studio; the onboarding scrape never writes a policy_* attribute.

Reading never throws:
- an attribute the variant doesn't have at all uses the built-in default below;
- a blank value means the store has no such rule (see each reader for what that does);
- a value that can't be parsed logs a warning and uses the built-in default.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

log = logging.getLogger(__name__)

# The built-in defaults: the values config/variant_attributes.yaml ships, used when the
# attribute is missing or can't be parsed.
DEFAULTS = {
    "policy_order_change_cutoff": "until shipped",
    "policy_partial_cancellation": "no",
    "policy_instore_returns": "yes",
    "policy_return_window_days": "30",
    "policy_pending_charge_release_days": "5 to 7 business days",
    "policy_late_order_grace_days": "3",
    "policy_missing_parcel_wait_days": "2",
    "policy_pickup_hold_days": "7",
    "policy_id_required": "a photo ID and your order confirmation email",
    "policy_uncollected_pickup_cancelled": "yes",
}

_MISSING = object()
_YES = {"yes", "y", "true", "allowed", "we do", "yes we do"}
_NO = {"no", "n", "false", "not allowed", "we don't", "no we don't"}
_UNITS = {
    "minute": 1, "min": 1, "mins": 1, "minutes": 1,
    "hour": 60, "hr": 60, "hrs": 60, "hours": 60,
    "day": 1440, "days": 1440,
    "week": 10080, "weeks": 10080,
}  # fmt: skip
_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "fourteen": 14, "thirty": 30,
}  # fmt: skip


@func_description("[UTIL] Store policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Store policy module."


def raw(conv, name: str) -> str | None:
    """The attribute's text: None if the variant doesn't have it (use the default), '' if
    blank."""
    variant = getattr(conv, "variant", None) if conv is not None else None
    value = getattr(variant, name, _MISSING) if variant is not None else _MISSING
    if value is _MISSING:
        return None
    return " ".join(str(value or "").split())


def _bad(name: str, value: str) -> None:
    log.warning(
        "Can't read %s=%r; using the template default %r", name, value, DEFAULTS[name]
    )


# ---- Parsers: never throw; None means "couldn't parse" ----


def parse_number(text: str) -> int | None:
    """'30', '30 days', 'thirty' -> 30."""
    text = str(text or "").strip().lower()
    match = re.match(r"^(\d+)(?:\.0+)?\b", text)
    if match:
        return int(match.group(1))
    first = text.split()[0] if text.split() else ""
    return _WORD_NUMBERS.get(first)


def parse_duration(text: str, unit: str = "hours") -> int | None:
    """Minutes in '90 minutes', '24 hours', '2 days', '1 week', or a bare number in `unit`."""
    text = str(text or "").strip().lower()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-z]*)", text)
    if not match:
        return None
    amount, word = float(match.group(1)), match.group(2) or unit
    if word not in _UNITS:
        return None
    return int(round(amount * _UNITS[word]))


def parse_day_range(text: str) -> tuple[int, int, bool] | None:
    """'5 to 7 business days' -> (5, 7, True); '3' -> (3, 3, True); '10 days' -> (10, 10,
    False). A bare number counts business days."""
    text = str(text or "").strip().lower().replace("–", "-").replace("—", "-")
    match = re.fullmatch(
        r"(\d+)(?:\s*(?:-|to)\s*(\d+))?\s*(business days?|working days?|days?|calendar days?)?",
        text,
    )
    if not match:
        return None
    low = int(match.group(1))
    high = int(match.group(2) or low)
    if high < low:
        return None
    unit = match.group(3) or "business days"
    return low, high, not unit.startswith(("day", "calendar"))


def parse_yes_no(text: str) -> bool | None:
    text = re.sub(r"[^a-z' ]", "", str(text or "").strip().lower()).strip()
    if text in _YES:
        return True
    if text in _NO:
        return False
    return None


def parse_money(text: str) -> float | None:
    """'$50', '50', '$12.50' -> the amount; 'free' or 'none' -> 0."""
    text = str(text or "").strip().lower().replace(",", "")
    if text in {"free", "none", "no charge", "0"}:
        return 0.0
    match = re.fullmatch(r"\$?\s*(\d+(?:\.\d{1,2})?)(?:\s*(?:usd|dollars))?", text)
    return float(match.group(1)) if match else None


def parse_list(text: str) -> list[str]:
    """One item per line (or comma-separated on one line)."""
    lines = [line.strip(" -•\t") for line in str(text or "").splitlines()]
    items = [line for line in lines if line]
    if len(items) == 1 and "," in items[0]:
        items = [part.strip() for part in items[0].split(",") if part.strip()]
    return items


# ---- Typed readers ----


def _value(conv, name: str) -> str | None:
    """The attribute's text, the default when the variant doesn't have it, '' when blank."""
    text = raw(conv, name)
    return DEFAULTS[name] if text is None else text


def _number(conv, name: str, blank):
    text = _value(conv, name)
    if not text:
        return blank
    number = parse_number(text)
    if number is None:
        _bad(name, text)
        return parse_number(DEFAULTS[name])
    return number


def _yes_no(conv, name: str, blank: bool) -> bool:
    text = _value(conv, name)
    if not text:
        return blank
    answer = parse_yes_no(text)
    if answer is None:
        _bad(name, text)
        return bool(parse_yes_no(DEFAULTS[name]))
    return answer


def say_minutes(minutes: int) -> str:
    """1440 -> '24 hours'; 2880 -> '2 days'; 90 -> '90 minutes'."""
    if minutes % 1440 == 0 and minutes > 1440:
        n, word = minutes // 1440, "day"
    elif minutes % 60 == 0:
        n, word = minutes // 60, "hour"
    else:
        n, word = minutes, "minute"
    return f"{n} {word}{'' if n == 1 else 's'}"


def change_cutoff_minutes(conv) -> int | None:
    """How long after ordering an unshipped order can still be cancelled or re-addressed, in
    minutes; None means until it ships. Blank, or 'until shipped', is until it ships."""
    name = "policy_order_change_cutoff"
    text = _value(conv, name)
    if not text or re.search(
        r"\b(ship|shipped|ships|dispatch|dispatched)\b", text, re.IGNORECASE
    ):
        return None
    minutes = parse_duration(text, unit="hours")
    if minutes is None:
        _bad(name, text)
        return None
    return minutes


def partial_cancellation(conv) -> bool:
    """Whether single items can be cancelled (by the team). Blank: no whole-order rule, so
    yes."""
    return _yes_no(conv, "policy_partial_cancellation", blank=True)


def instore_returns(conv) -> bool:
    """Whether online orders can be returned in store. Blank: no."""
    return _yes_no(conv, "policy_instore_returns", blank=False)


def return_window_days(conv) -> int | None:
    """Days allowed to return an item. Blank: no window to state (None)."""
    return _number(conv, "policy_return_window_days", blank=None)


def charge_release(conv) -> str:
    """How long a pending charge takes to drop off after a cancellation, as said aloud
    ('5 to 7 business days'). Blank: '' (no timeframe is quoted)."""
    name = "policy_pending_charge_release_days"
    text = _value(conv, name)
    if not text:
        return ""
    parsed = parse_day_range(text)
    if parsed is None:
        _bad(name, text)
        parsed = parse_day_range(DEFAULTS[name])
    low, high, business = parsed
    unit = "business day" if business else "day"
    if low == high:
        return f"{low} {unit}{'' if low == 1 else 's'}"
    return f"{low} to {high} {unit}s"


def late_grace_days(conv) -> int:
    """Business days past the expected date before the team is offered. Blank: no grace, 0."""
    return _number(conv, "policy_late_order_grace_days", blank=0)


def missing_parcel_wait_days(conv) -> int | None:
    """Days to wait for a parcel marked delivered before calling back. Blank: no wait (None)."""
    return _number(conv, "policy_missing_parcel_wait_days", blank=None)


def pickup_hold_days(conv) -> int | None:
    """Days a pickup order is held. Blank: no hold period stated (None)."""
    return _number(conv, "policy_pickup_hold_days", blank=None)


def id_required(conv) -> str:
    """What to bring to collect a pickup order. Blank: nothing ('')."""
    text = _value(conv, "policy_id_required")
    if text.lower().rstrip(".") in {"none", "no", "nothing", "n/a"}:
        return ""
    return text.rstrip(".")


def uncollected_pickup_cancelled(conv) -> bool:
    """Whether a pickup order nobody collects is cancelled. Blank: no."""
    return _yes_no(conv, "policy_uncollected_pickup_cancelled", blank=False)


# The safety lines are written with the US number; local_emergency swaps in the business's.
US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER = "112"  # the EU and everywhere else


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
    """The business's emergency number, from its timezone: 999 in the UK and the Crown
    dependencies, 911 in COUNTRIES_ON_911 (the US, its territories, Canada and the others that
    use it), and 112 anywhere else, including a blank timezone or one with no country."""
    country = site_country(conv)
    if country in UK_COUNTRIES:
        return UK_EMERGENCY_NUMBER
    if country in COUNTRIES_ON_911:
        return US_EMERGENCY_NUMBER
    return EMERGENCY_NUMBER


def local_emergency(conv, line: str) -> str:
    """A safety line written with 911, with the business's emergency number."""
    return line.replace(US_EMERGENCY_NUMBER, emergency_number(conv))
