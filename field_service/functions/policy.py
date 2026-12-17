"""Business rules the tools enforce or quote, read from the `policy_*` variant attributes.

Each attribute ships with a template default (config/variant_attributes.yaml, listed in
context/CONTEXT.MD) for the business to confirm in Studio. The onboarding scrape never writes
`policy_*` names, so these values only change by hand.

Reading never throws:
- attribute missing from the variant: the built-in default below;
- blank: the business has no such rule (no fee, nobody required at home, no jobs declined, no
  area list, no emergency team), except where "none" makes no sense (booking notice, booking
  horizon), which fall back to the built-in default;
- unparseable: a warning is logged and the built-in default is used.
"""

import functools
import importlib.resources
import logging
import math
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

# Built-in defaults: the same values the template ships in config/variant_attributes.yaml.
DEFAULTS = {
    "policy_services_not_offered": "",
    "policy_service_area": "",
    "policy_callout_fee": "$89",
    "policy_estimate_fee": "$0",
    "policy_after_hours_fee": "$150",
    "policy_emergency_service": "Our emergency team can get someone out the same day, at any hour.",
    "policy_min_booking_notice": "2 hours",
    "policy_booking_horizon_days": "14",
    "policy_adult_present_required": "Someone 18 or over",
    "policy_cancellation_notice": "24 hours",
    "policy_cancellation_fee": "$50",
}

MINUTES_PER = {"minute": 1, "hour": 60, "day": 1440, "week": 10080}
_UNIT = re.compile(r"^(min(ute)?s?|m|hours?|hrs?|h|days?|d|weeks?|wks?|w)$")
_NONE_WORDS = {"none", "no", "n/a", "na", "no fee", "free", "nothing", "-"}


@func_description(
    "[UTIL] Business-rule attributes and their parsing, not callable directly"
)
def policy(conv: Conversation):
    return "Policy helpers module."


# --- Parsing (pure; None means unparseable) ----------------------------------------------------


def parse_minutes(text: str, bare_unit: str = "minute") -> int | None:
    """'90 minutes', '24 hours', '2 days', '1 week', '24-hour'; a bare number is in `bare_unit`."""
    value = (text or "").strip().lower().replace("-", " ")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-z]*)\.?", value)
    if not m:
        return None
    amount, unit = float(m.group(1)), m.group(2)
    if not unit:
        per = MINUTES_PER[bare_unit]
    elif _UNIT.match(unit):
        key = {"m": "minute", "h": "hour", "d": "day", "w": "week"}.get(unit[0])
        per = MINUTES_PER[key]
    else:
        return None
    return int(round(amount * per))


def parse_money(text: str) -> float | None:
    """'$89', '89', '$89.50', '1,200 dollars', '£89', '€89'; 'free', 'none' and 'no fee' are 0."""
    value = (text or "").strip().lower()
    if value in _NONE_WORDS:
        return 0.0
    m = re.fullmatch(
        r"[$£€]?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?\s*(dollars?|usd|pounds?|gbp|euros?|eur)?",
        value,
    )
    if not m:
        return None
    return float(m.group(1).replace(",", "") + (m.group(2) or ""))


def parse_currency(text: str) -> str:
    """The currency symbol an amount is typed with: '£89' and '89 pounds' are '£', '€89' and
    '89 euros' '€'; anything else '$'."""
    m = re.search(r"[£€]|pound|gbp|euro|eur", (text or "").lower())
    if not m:
        return "$"
    return "£" if m.group(0) in ("£", "pound", "gbp") else "€"


def parse_number(text: str) -> int | None:
    """'14', '14 days', '2 weeks' (a horizon is counted in days)."""
    minutes = parse_minutes(text, bare_unit="day")
    if minutes is None:
        return None
    return minutes // MINUTES_PER["day"]


def parse_list(text: str) -> list[str]:
    """One item per line; a single line may use commas or semicolons. Bullets are dropped."""
    lines = [x for x in (text or "").splitlines() if x.strip()]
    if len(lines) == 1:
        lines = re.split(r"[;,]", lines[0])
    items = [re.sub(r"^\s*[-*•]\s*", "", x).strip().rstrip(".") for x in lines]
    return [x for x in items if x]


# --- Reading ----------------------------------------------------------------------------------


def raw(conv, name: str) -> str:
    """The attribute's text: '' when blank, the built-in default when the variant lacks it."""
    variant = getattr(conv, "variant", None)
    value = getattr(variant, name, None) if variant is not None else None
    if value is None:
        return DEFAULTS[name]
    return str(value).strip()


def _fallback(conv, name: str, value: str):
    conv.log.warning(
        "Unparseable policy attribute, using the default", attribute=name, value=value
    )
    return DEFAULTS[name]


def _money(conv, name: str) -> float:
    """The amount, 0 when blank (no fee)."""
    value = raw(conv, name)
    if not value:
        return 0.0
    amount = parse_money(value)
    if amount is None:
        amount = parse_money(_fallback(conv, name, value)) or 0.0
    return amount


def _currency(conv, name: str) -> str:
    """The symbol the fee is said with: the attribute's own, or the default's when it doesn't
    parse."""
    value = raw(conv, name)
    return parse_currency(value if parse_money(value) is not None else DEFAULTS[name])


def _duration(conv, name: str, blank_default: bool) -> int | None:
    """Minutes; blank is the default when `blank_default`, else None (no rule)."""
    value = raw(conv, name)
    if not value:
        return parse_minutes(DEFAULTS[name]) if blank_default else None
    minutes = parse_minutes(value)
    if minutes is None:
        minutes = parse_minutes(_fallback(conv, name, value))
    return minutes


def booking_horizon_days(conv) -> int:
    """How many days ahead visits can be booked. Blank or 0: the default."""
    name = "policy_booking_horizon_days"
    value = raw(conv, name)
    days = parse_number(value) if value else None
    if value and not days:
        days = parse_number(_fallback(conv, name, value))
    return days or parse_number(DEFAULTS[name])


def min_booking_notice_minutes(conv) -> int:
    """Notice needed before a regular visit. Blank: the default (2 hours)."""
    return _duration(conv, "policy_min_booking_notice", blank_default=True)


def notice_days(minutes: int) -> int:
    """A notice of a day or more counts in calendar days, rounded up: 1 day is from tomorrow."""
    return math.ceil(minutes / MINUTES_PER["day"])


def cancellation_notice_minutes(conv) -> int | None:
    """Notice needed to cancel or move without the fee. Blank: no notice rule (None)."""
    return _duration(conv, "policy_cancellation_notice", blank_default=False)


def callout_fee(conv) -> float:
    return _money(conv, "policy_callout_fee")


def estimate_fee(conv) -> float:
    return _money(conv, "policy_estimate_fee")


def after_hours_fee(conv) -> float:
    return _money(conv, "policy_after_hours_fee")


def cancellation_fee(conv) -> float:
    return _money(conv, "policy_cancellation_fee")


def adult_present_required(conv) -> str:
    """Who must be home for an indoor visit, '' when nobody has to be."""
    return raw(conv, "policy_adult_present_required").rstrip(".")


def emergency_service(conv) -> str:
    """The emergency service in a sentence, '' when there's none (blank, 'no' or 'none')."""
    value = raw(conv, "policy_emergency_service")
    if re.match(r"(no|none|n/a)\b", value.lower()):
        return ""
    return value


def services_not_offered(conv) -> list[str]:
    return parse_list(raw(conv, "policy_services_not_offered"))


def service_area(conv) -> list[str]:
    return parse_list(raw(conv, "policy_service_area"))


# --- Saying them ------------------------------------------------------------------------------


def say_money(amount: float, currency: str = "$") -> str:
    """'$89', '$89.50', '£89'."""
    return (
        f"{currency}{amount:,.0f}"
        if amount == int(amount)
        else f"{currency}{amount:,.2f}"
    )


def a_or_an(amount: float) -> str:
    """The article before the spoken amount: 'an $89 fee', 'an $18 fee', 'a $50 fee'."""
    digits = str(int(amount))
    spoken_vowel = digits.startswith("8") or (
        digits[:2] in ("11", "18") and len(digits) in (2, 5, 8)
    )
    return "an" if spoken_vowel else "a"


def say_duration(minutes: int) -> str:
    """'24 hours', '2 days', '90 minutes', '1 hour'."""
    for unit in ("week", "day", "hour"):
        per = MINUTES_PER[unit]
        if (
            minutes >= per
            and minutes % per == 0
            and not (unit == "day" and minutes < 2880)
        ):
            n = minutes // per
            return f"{n} {unit}{'s' if n != 1 else ''}"
    if minutes % 60 == 0:
        n = minutes // 60
        return f"{n} hour{'s' if n != 1 else ''}"
    return f"{minutes} minute{'s' if minutes != 1 else ''}"


def notice_phrase(minutes: int) -> str:
    """'1 day's notice', '24 hours' notice'."""
    said = say_duration(minutes)
    return said + ("' notice" if said.endswith("s") else "'s notice")


def say_ahead(days: int) -> str:
    """'a week', 'two weeks', '30 days'."""
    words = {7: "a week", 14: "two weeks", 21: "three weeks", 28: "four weeks"}
    return words.get(days, f"{days} day{'s' if days != 1 else ''}")


def say_horizon(days: int) -> str:
    """'the next two weeks', 'the next week', 'the next 30 days'."""
    words = {7: "week", 14: "two weeks", 21: "three weeks", 28: "four weeks"}
    return f"the next {words[days]}" if days in words else f"the next {days} days"


def callout_line(conv) -> str:
    fee = callout_fee(conv)
    if not fee:
        return "There's no call-out fee."
    currency = _currency(conv, "policy_callout_fee")
    return f"There's {a_or_an(fee)} {say_money(fee, currency)} call-out fee."


def estimate_line(conv) -> str:
    fee = estimate_fee(conv)
    if not fee:
        return "Estimates are free."
    return f"Estimates cost {say_money(fee, _currency(conv, 'policy_estimate_fee'))}."


def after_hours_line(conv) -> str:
    fee = after_hours_fee(conv)
    if not fee:
        return "There's no extra charge for an emergency call-out."
    return f"The emergency call-out fee is {say_money(fee, _currency(conv, 'policy_after_hours_fee'))}."


def home_sentence(conv) -> str:
    """'Someone 18 or over will need to be home to let the technician in.', '' for nobody. A
    whole sentence typed by the business is said as written."""
    who = adult_present_required(conv)
    if not who:
        return ""
    if len(who.split()) > 6 or re.search(
        r"\b(must|needs?|will|should|has to|have to)\b", who, re.IGNORECASE
    ):
        return who + "."
    return f"{who[0].upper()}{who[1:]} will need to be home to let the technician in."


def late_fee_sentence(conv, hours_away: float | None, action: str) -> str:
    """'Just so you know, as it's less than 24 hours away, there's a $50 cancellation fee.' when
    the visit starts inside the notice and there's a fee; '' otherwise. `action` is 'cancellation'
    or 'late-change'."""
    notice = cancellation_notice_minutes(conv)
    fee = cancellation_fee(conv)
    if not notice or not fee or hours_away is None or not 0 <= hours_away * 60 < notice:
        return ""
    return (
        f"Just so you know, as it's less than {say_duration(notice)} away, there's "
        f"{a_or_an(fee)} {say_money(fee, _currency(conv, 'policy_cancellation_fee'))} {action} fee."
    )


def cancellation_line(conv) -> str:
    """The policy in a sentence, for a caller who asks."""
    notice = cancellation_notice_minutes(conv)
    fee = cancellation_fee(conv)
    if not notice or not fee:
        return "There's no charge for cancelling or moving a visit."
    return (
        f"You can cancel or move a visit free of charge up to {say_duration(notice)} before it; "
        f"after that there's {a_or_an(fee)} "
        f"{say_money(fee, _currency(conv, 'policy_cancellation_fee'))} fee."
    )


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
