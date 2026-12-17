"""The practice's policies: the policy_* variant attributes, read and parsed in one place.

Each policy ships a template default (config/variant_attributes.yaml, listed in
context/CONTEXT.MD) for the business to confirm. Values are written the way an owner
types them in Studio: "24 hours", "$25", "21", one list item per line.

- A blank value means the practice has no such rule (no fee, no notice, nothing to bring).
  Where "none" makes no sense (the booking horizon, the emergency number), blank uses the
  built-in default below. Blank appointment types: any type the caller names.
- A value that doesn't parse logs a warning and uses the built-in default. Parsing never
  throws.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>

# The built-in defaults: the same values config/variant_attributes.yaml ships.
DEFAULTS = {
    "policy_booking_horizon_days": "21",
    "policy_same_day_appointments": "",
    "policy_appointment_types": "",
    "policy_new_customers_accepted": "Yes, we're taking new patients.",
    "policy_documents_to_bring": (
        "a photo ID\nyour dental insurance card\na list of any medicines you take"
    ),
    "policy_arrive_early": "15 minutes",
    "policy_adult_present_required": "a parent or guardian",
    "policy_cancellation_notice": "24 hours",
    "policy_cancellation_fee": "$25",
    "policy_late_arrival_grace": "15 minutes",
    "policy_emergency_number": "",
    "policy_crisis_number": "",
    "policy_insurance_accepted": "",
    "policy_holiday_closures": (
        "New Year's Day\nMemorial Day\nIndependence Day\nLabor Day\nThanksgiving Day\nChristmas Day"
    ),
}

UNITS = {"minute": 1, "min": 1, "hour": 60, "hr": 60, "day": 1440, "week": 10080}


@func_description("[UTIL] Practice policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Policy helpers module."


def raw(conv, name: str) -> str:
    """The attribute as typed, stripped. Missing or None reads as blank."""
    variant = getattr(conv, "variant", None)
    try:
        value = getattr(variant, name, "") if variant else ""
    except Exception:
        value = ""
    return str(value or "").strip()


def _warn(conv, name: str, value: str) -> None:
    try:
        conv.log.warning(
            f"{name} unreadable; using the template default", value=value[:80]
        )
    except Exception:
        pass


# --- Parsers: never throw; None means the text didn't parse --------------------


def parse_minutes(text: str, bare_unit: str = "minutes") -> int | None:
    """'90 minutes', '24 hours', '2 days', '1 week', or a bare number in `bare_unit`."""
    value = str(text or "").strip().lower()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-z]*)\.?", value)
    if not match:
        return None
    number, unit = float(match.group(1)), match.group(2) or bare_unit
    factor = next((f for word, f in UNITS.items() if unit.startswith(word)), None)
    return None if factor is None else int(round(number * factor))


def parse_number(text: str) -> int | None:
    match = re.fullmatch(r"(\d+)\s*(days?)?", str(text or "").strip().lower())
    return int(match.group(1)) if match else None


def parse_money(text: str) -> str | None:
    """'$25', '25', '25.00', 'USD 25', '£30' -> '$25' / '£30'. None if no amount."""
    value = str(text or "").strip()
    match = re.fullmatch(
        r"(?:usd\s*)?([$£€])?\s*(\d+(?:\.\d{1,2})?)\s*(?:dollars|usd)?", value, re.IGNORECASE
    )
    if not match:
        return None
    symbol, amount = match.group(1) or "$", match.group(2)
    amount = amount.removesuffix(".00")
    return f"{symbol}{amount}"


def parse_list(text: str) -> list[str]:
    """One item per line (commas or semicolons work too), bullets stripped."""
    lines = str(text or "").splitlines()
    if len(lines) == 1:
        lines = re.split(r"[;,]", lines[0])
    items = [re.sub(r"^\s*[-*•]\s*", "", line).strip() for line in lines]
    return [item for item in items if item]


def parse_yes_no(text: str) -> bool | None:
    value = str(text or "").strip().lower()
    if re.match(r"^(yes|y|true|on|we do|allowed)\b", value):
        return True
    if re.match(r"^(no|n|false|off|we don.t|not)\b", value):
        return False
    return None


# --- Typed reads -------------------------------------------------------------


def minutes(conv, name: str, bare_unit: str = "minutes", blank_default: bool = False):
    """Minutes, or None when blank (no such rule). Unparseable: the built-in default."""
    text = raw(conv, name)
    if not text:
        return parse_minutes(DEFAULTS[name], bare_unit) if blank_default else None
    parsed = parse_minutes(text, bare_unit)
    if parsed is None:
        _warn(conv, name, text)
        return parse_minutes(DEFAULTS[name], bare_unit)
    return parsed


def money(conv, name: str) -> str | None:
    """'$25', or None when blank (no fee). Unparseable: the built-in default."""
    text = raw(conv, name)
    if not text:
        return None
    parsed = parse_money(text)
    if parsed is None:
        _warn(conv, name, text)
        return parse_money(DEFAULTS[name])
    return None if re.fullmatch(r"\D?0+(\.0+)?", parsed) else parsed


def items(conv, name: str, blank_default: bool = False) -> list[str]:
    """The list, or [] when blank (none). blank_default: blank uses the built-in list."""
    text = raw(conv, name)
    if not text and blank_default:
        text = DEFAULTS[name]
    return parse_list(text)


def text(conv, name: str) -> str:
    return raw(conv, name)


# --- The practice's policies ---------------------------------------------------


def booking_horizon_days(conv) -> int:
    """How many days ahead appointments can be booked. Blank or 0: the default (21)."""
    value = raw(conv, "policy_booking_horizon_days")
    parsed = parse_number(value) if value else None
    if value and not parsed:
        _warn(conv, "policy_booking_horizon_days", value)
    return parsed or int(DEFAULTS["policy_booking_horizon_days"])


def say_days(days: int) -> str:
    """21 -> 'three weeks', 14 -> 'two weeks', 7 -> 'a week', 30 -> '30 days'."""
    words = {1: "a", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 8: "eight"}
    if days % 7 == 0 and days // 7 in words:
        weeks = days // 7
        return "a week" if weeks == 1 else f"{words[weeks]} weeks"
    return "a day" if days == 1 else f"{days} days"


def same_day_by_phone(conv) -> bool:
    """Whether same-day appointments are booked by phone. Blank: no restriction (yes)."""
    value = raw(conv, "policy_same_day_appointments")
    if not value:
        return True
    parsed = parse_yes_no(value)
    if parsed is None:
        _warn(conv, "policy_same_day_appointments", value)
        return parse_yes_no(DEFAULTS["policy_same_day_appointments"]) is not False
    return parsed


def appointment_types(conv) -> list[str]:
    """The types bookable by phone. Blank ([]): any type the caller names."""
    return items(conv, "policy_appointment_types")


def say_list(values: list[str], joiner: str = "and") -> str:
    if len(values) <= 1:
        return "".join(values)
    return f"{', '.join(values[:-1])} {joiner} {values[-1]}"


def say_duration(total: int) -> str:
    """1440 -> '24 hours', 2880 -> '48 hours', 15 -> '15 minutes', 10080 -> '7 days'."""
    if total % 1440 == 0 and total > 2880:
        n = total // 1440
        return f"{n} days"
    if total % 60 == 0:
        n = total // 60
        return "an hour" if n == 1 else f"{n} hours"
    return "a minute" if total == 1 else f"{total} minutes"


def cancellation_notice_minutes(conv) -> int | None:
    """Notice needed to cancel or move without the fee; None when blank (any notice)."""
    return minutes(conv, "policy_cancellation_notice", bare_unit="hours")


def cancellation_fee(conv) -> str | None:
    return money(conv, "policy_cancellation_fee")


def cancellation_policy(conv) -> str:
    """The policy as a sentence, for a caller who asks."""
    notice = cancellation_notice_minutes(conv)
    fee = cancellation_fee(conv)
    if not notice:
        return "You can cancel or move an appointment at any time, with no fee."
    line = f"We ask for at least {say_duration(notice)}' notice to cancel or move an appointment"
    if fee:
        return f"{line}. With less notice, or if you miss it, there's a {fee} fee."
    return f"{line}."


def late_notice_line(conv, minutes_away: float) -> str:
    """The fee line when a cancel or move is inside the notice window, else ''."""
    notice = cancellation_notice_minutes(conv)
    fee = cancellation_fee(conv)
    if not notice or not fee or minutes_away >= notice:
        return ""
    return f"As it's less than {say_duration(notice)} away, there's a {fee} late-cancellation fee."


def late_arrival_grace(conv) -> int | None:
    return minutes(conv, "policy_late_arrival_grace")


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


def is_us(conv) -> bool:
    """The US script (Poison Control, 988): the variant's timezone is in the US, its
    territories or Canada, all of which are in COUNTRIES_ON_911, so the number given with it is
    911 too."""
    return site_country(conv) in ("US", "CA", *US_TERRITORIES)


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


def crisis_number(conv) -> str:
    """The crisis line, used in any language when set. Blank: 988 on a US agent; otherwise no
    crisis line is given (the safety line still gives the emergency number)."""
    return raw(conv, "policy_crisis_number") or ("988" if is_us(conv) else "")


def first_visit_line(conv) -> str:
    """What to bring and when to arrive, as one sentence. '' when neither is set."""
    bring = items(conv, "policy_documents_to_bring")
    early = minutes(conv, "policy_arrive_early")
    parts = []
    if bring:
        parts.append(f"bring {say_list(bring)}")
    if early:
        parts.append(f"arrive {say_duration(early)} early")
    if not parts:
        return (
            "You don't need to bring anything in particular, and just arrive on time."
        )
    return f"Please {', and '.join(parts)}."


def guardian_line(conv, patient_dob: str, today_: date) -> str:
    """For a patient under 18: who must come with them. '' for an adult, or when blank."""
    who = raw(conv, "policy_adult_present_required")
    try:
        born = date.fromisoformat(str(patient_dob or "")[:10])
    except ValueError:
        return ""
    age = (
        today_.year - born.year - ((today_.month, today_.day) < (born.month, born.day))
    )
    if not who or age >= 18:
        return ""
    return f"As they're under 18, {who} needs to come with them."


def insurance_line(conv) -> str:
    plans = items(conv, "policy_insurance_accepted")
    return f"We accept {say_list(plans)}." if plans else ""


# --- Holiday closures --------------------------------------------------------

MONTHS = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
]  # fmt: skip


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The nth weekday of a month (n=-1: the last)."""
    if n > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


NAMED_HOLIDAYS = {
    "new year": lambda y: date(y, 1, 1),
    "martin luther king": lambda y: _nth_weekday(y, 1, 0, 3),
    "presidents": lambda y: _nth_weekday(y, 2, 0, 3),
    "memorial day": lambda y: _nth_weekday(y, 5, 0, -1),
    "juneteenth": lambda y: date(y, 6, 19),
    "independence day": lambda y: date(y, 7, 4),
    "fourth of july": lambda y: date(y, 7, 4),
    "4th of july": lambda y: date(y, 7, 4),
    "labor day": lambda y: _nth_weekday(y, 9, 0, 1),
    "columbus": lambda y: _nth_weekday(y, 10, 0, 2),
    "veterans": lambda y: date(y, 11, 11),
    "thanksgiving": lambda y: _nth_weekday(y, 11, 3, 4),
    "day after thanksgiving": lambda y: _nth_weekday(y, 11, 3, 4) + timedelta(days=1),
    "christmas eve": lambda y: date(y, 12, 24),
    "christmas": lambda y: date(y, 12, 25),
    "new year's eve": lambda y: date(y, 12, 31),
}


def holiday_dates(item: str, year: int) -> date | None:
    """'Thanksgiving Day', 'December 24', '12/24', '2026-12-24' -> that date in `year`
    (an ISO date keeps its own year). None if it doesn't parse."""
    value = item.strip().lower()
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", value)
    try:
        if match:
            return date(*(int(g) for g in match.groups()))
        match = re.match(r"^(\d{1,2})/(\d{1,2})$", value)
        if match:
            return date(year, int(match.group(1)), int(match.group(2)))
        match = re.match(r"^([a-z]+)\.?\s+(\d{1,2})(st|nd|rd|th)?\b", value)
        if match:
            month = next(
                (
                    i
                    for i, m in enumerate(MONTHS, 1)
                    if m.startswith(match.group(1)[:3])
                ),
                0,
            )
            if month:
                return date(year, month, int(match.group(2)))
    except ValueError:
        return None
    # Longest name first, so "day after thanksgiving" beats "thanksgiving".
    for name in sorted(NAMED_HOLIDAYS, key=len, reverse=True):
        if name.replace("'", "") in value.replace("'", "").replace("’", ""):
            return NAMED_HOLIDAYS[name](year)
    return None


def is_holiday(conv, day: date) -> bool:
    """True when the practice's holiday closures include this day. Blank: no closures."""
    listed = items(conv, "policy_holiday_closures")
    if not listed:
        return False
    found, unread = False, []
    for entry in listed:
        when = holiday_dates(entry, day.year)
        if when is None:
            unread.append(entry)
        elif when == day:
            found = True
    if unread:
        _warn(conv, "policy_holiday_closures", "; ".join(unread))
        if len(unread) == len(listed):
            return any(
                holiday_dates(e, day.year) == day
                for e in parse_list(DEFAULTS["policy_holiday_closures"])
            )
    return found
