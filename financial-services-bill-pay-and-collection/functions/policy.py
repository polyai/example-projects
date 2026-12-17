"""Business rules from the variant's `policy_*` attributes, with the template's defaults.

Each rule that changes what the agent does (the phone payment cap, how far ahead a payment can
go, fees, cut-off and clearing times, payment arrangements, card limits, the fraud line's hours,
who else may use an account) is a `policy_*` variant attribute. The template ships a default
for each; the business confirms or changes it in Studio. The onboarding scrape never writes
`policy_*` names.

Reading never throws:
- a missing attribute uses the default in DEFAULTS;
- a blank one means the business has no such rule (no cap, no fee, no cut-off, no arrangements,
  no hours said, nobody but the account holder), except where "none" makes no sense (payment
  horizon, clearing days, card limits, payment methods): then the default;
- a value that doesn't parse logs a warning and uses the default.

Spoken facts reach the agent through tool returns and state variables set in code, never
through `{{attr:...}}`.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

# The template defaults, written as a business owner would write them in Studio. They must
# match config/variant_attributes.yaml and the "Defaults to confirm" table in
# context/CONTEXT.MD (tests/test_policy.py checks both).
DEFAULTS = {
    "policy_phone_payment_cap": "$2,500",
    "policy_payment_horizon_days": "30",
    "policy_phone_payment_methods": "card\nbank account",
    "policy_late_payment_fee": "$25",
    "policy_returned_payment_fee": "$25",
    "policy_payment_cutoff_time": "8 PM",
    "policy_pending_clear_days": "3",
    "policy_payment_plan_info": "It's a plan to spread what you owe over time.",
    "policy_card_limits_info": (
        "You can take out up to $500 a day at a cash machine, and spend up to $2,500 a day on "
        "your card."
    ),
    "policy_fraud_line_hours": "24 hours a day",
    "policy_third_party_access": "account holder only",
}

_NONE_WORDS = re.compile(
    r"^(none|no|n/?a|nil|free|no fee|no charge|not applicable)\.?$", re.IGNORECASE
)


@func_description("[UTIL] Business-rule defaults, not callable directly")
def policy(conv: Conversation):
    return "Policy helpers module."


# --- Reading ------------------------------------------------------------------


def raw(conv, name: str) -> str:
    """The attribute as typed, stripped. Missing (or no variant) → the default; blank → ''."""
    variant = getattr(conv, "variant", None)
    value = getattr(variant, name, None) if variant is not None else None
    if value is None:
        return DEFAULTS[name]
    return str(value).strip()


def _warn(conv, name: str, value: str) -> None:
    try:
        conv.log.warning(
            "Unparseable policy attribute, using the default", attribute=name
        )
    except Exception:
        pass


# --- Parsers (never throw; None when the text doesn't parse) --------------------------


def parse_money(text) -> float | None:
    """'$2,500', '2500', '$25.50', '30 dollars', '£25', '€25' -> float. 'none', '$0' -> 0.0."""
    s = str(text or "").strip()
    if _NONE_WORDS.match(s):
        return 0.0
    m = re.fullmatch(
        r"(?:(?:usd|gbp|eur)\s*)?[$£€]?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?"
        r"\s*(?:dollars?|usd|pounds?|gbp|euros?|eur)?\.?",
        s,
        re.IGNORECASE,
    )
    if not m:
        return None
    whole = int(m.group(1).replace(",", ""))
    cents = m.group(2) or "0"
    return round(whole + int(cents.ljust(2, "0")) / 100, 2)


def parse_currency(text) -> str:
    """The currency symbol an amount is typed with: '£25' and '25 pounds' are '£', '€25' and
    'EUR 25' '€'; anything else '$'."""
    m = re.search(r"[£€]|pound|gbp|euro|eur", str(text or "").lower())
    if not m:
        return "$"
    return "£" if m.group(0) in ("£", "pound", "gbp") else "€"


def parse_number(text) -> float | None:
    """'30', '3.5', '1,000' -> float; None otherwise."""
    m = re.fullmatch(r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?", str(text or "").strip())
    if not m:
        return None
    return float(m.group(1).replace(",", "") + (m.group(2) or ""))


_UNIT_MINUTES = {
    "minute": 1,
    "min": 1,
    "hour": 60,
    "hr": 60,
    "day": 24 * 60,
    "week": 7 * 24 * 60,
    "month": 30 * 24 * 60,
}


def parse_duration(text, unit: str = "minutes") -> float | None:
    """'90 minutes', '24 hours', '2 days', '4 weeks', or a bare number in `unit` -> that many
    `unit`s ('minutes', 'hours' or 'days'). None if it doesn't parse."""
    base = _UNIT_MINUTES[unit.rstrip("s")]
    s = str(text or "").strip().lower()
    bare = parse_number(s)
    if bare is not None:
        return bare
    m = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?|days?|weeks?|months?)",
        s.rstrip("."),
    )
    if not m:
        return None
    minutes = float(m.group(1)) * _UNIT_MINUTES[re.sub(r"s$", "", m.group(2))]
    return minutes / base


def parse_list(text) -> list[str]:
    """One item per line (or comma-separated on one line); bullets and blanks dropped."""
    s = str(text or "")
    lines = s.splitlines() if "\n" in s.strip() else s.split(",")
    items = [re.sub(r"^\s*[-*•]\s*", "", line).strip() for line in lines]
    return [i for i in items if i]


def parse_time(text) -> str | None:
    """'5 PM', '5pm', '17:00', '5:30 p.m.' -> '5 PM' or '5:30 PM'. None if it doesn't parse."""
    s = str(text or "").strip().lower().replace(".", "")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", s)
    if not m:
        return None
    hour, minute, half = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if minute > 59 or (half and not 1 <= hour <= 12) or hour > 23:
        return None
    if not half:
        if not m.group(2) and hour <= 12:
            return None  # "5" alone is ambiguous
        half = "pm" if hour >= 12 else "am"
        hour = hour - 12 if hour > 12 else (12 if hour == 0 else hour)
    return f"{hour}{f':{minute:02d}' if minute else ''} {half.upper()}"


# --- The rules ------------------------------------------------------------------


def _money_or_none(conv, name: str) -> float | None:
    """A money rule where blank (or 'none', '$0') means none."""
    text = raw(conv, name)
    if not text:
        return None
    value = parse_money(text)
    if value is None:
        _warn(conv, name, text)
        value = parse_money(DEFAULTS[name])
    return value or None


def _currency(conv, name: str) -> str:
    """The symbol a money rule is said with: the attribute's own, or the default's when it
    doesn't parse."""
    text = raw(conv, name)
    return parse_currency(text if parse_money(text) is not None else DEFAULTS[name])


def phone_payment_cap(conv) -> float | None:
    """The largest payment taken by phone; None means no cap (only the balance limits it)."""
    return _money_or_none(conv, "policy_phone_payment_cap")


def late_payment_fee(conv) -> float | None:
    """The late payment fee; None means none."""
    return _money_or_none(conv, "policy_late_payment_fee")


def returned_payment_fee(conv) -> float | None:
    """The returned payment fee; None means none."""
    return _money_or_none(conv, "policy_returned_payment_fee")


def _whole_days(conv, name: str) -> int:
    """A day count where blank makes no sense: blank or unparseable → the default."""
    default = int(parse_number(DEFAULTS[name]))
    text = raw(conv, name)
    if not text:
        return default
    value = parse_duration(text, "days")
    if value is None or value < 1:
        _warn(conv, name, text)
        return default
    return int(value)


def payment_horizon_days(conv) -> int:
    """How many days ahead a payment can be scheduled."""
    return _whole_days(conv, "policy_payment_horizon_days")


def pending_clear_days(conv) -> int:
    """How many days pending items usually take to clear."""
    return _whole_days(conv, "policy_pending_clear_days")


CARD, BANK = "card", "bank account"
_KIND_WORDS = {
    CARD: re.compile(
        r"\b(cards?|debit|credit|visa|mastercard|amex|american express|discover)\b"
    ),
    BANK: re.compile(r"\b(bank|checking|savings|ach|account)\b"),
}


def _kinds(text: str) -> set[str]:
    found = set()
    for item in parse_list(text):
        for kind, words in _KIND_WORDS.items():
            if words.search(item.lower()):
                found.add(kind)
    return found


def phone_payment_methods(conv) -> set[str]:
    """Which kinds of method on file a phone payment may use: {'card', 'bank account'}. Blank
    or unrecognised → the default (both)."""
    name = "policy_phone_payment_methods"
    text = raw(conv, name)
    kinds = _kinds(text) if text else set()
    if not kinds:
        if text:
            _warn(conv, name, text)
        kinds = _kinds(DEFAULTS[name])
    return kinds


def method_kind(method: str) -> str:
    """'Visa ending 4242' -> 'card'; 'checking account ending 6789' -> 'bank account'."""
    text = str(method or "").lower()
    if re.search(r"\b(checking|savings|bank)\b", text):
        return BANK
    return CARD


def payment_cutoff_time(conv) -> str:
    """The same-day posting cut-off as said ('5 PM'); '' means no cut-off."""
    name = "policy_payment_cutoff_time"
    text = raw(conv, name)
    if not text:
        return ""
    said = parse_time(text)
    if said is None:
        _warn(conv, name, text)
        said = parse_time(DEFAULTS[name])
    return said


def arrangement_info(conv) -> str:
    """How payment arrangements work; '' means the business doesn't offer them."""
    return raw(conv, "policy_payment_plan_info")


def card_limits(conv) -> str:
    """The card limits sentence. Blank → the default (every card has limits)."""
    return raw(conv, "policy_card_limits_info") or DEFAULTS["policy_card_limits_info"]


def fraud_line_hours(conv) -> str:
    """When the fraud line is open, as said after 'open' ('24 hours a day'); '' means the hours
    aren't said."""
    return raw(conv, "policy_fraud_line_hours")


_HOLDER_ONLY = re.compile(
    r"^(the )?(account ?holders?|holders?)( only)?\.?$|^(none|no|nobody)\.?$", re.IGNORECASE
)


def third_party_access(conv) -> str:
    """Who other than the account holder may use the account by phone; '' means nobody (blank,
    or 'account holder only')."""
    text = raw(conv, "policy_third_party_access")
    return "" if not text or _HOLDER_ONLY.match(text) else text


# --- Facts the agent words itself (state variables and tool returns) -----------------


def say_money(amount: float, currency: str = "$") -> str:
    value = round(float(amount or 0), 2)
    return (
        f"{currency}{int(value):,}"
        if value == int(value)
        else f"{currency}{value:,.2f}"
    )


def fees_line(conv) -> str:
    """Both fees as plain facts; the agent gives only the one asked about, in its own words."""
    late, returned = late_payment_fee(conv), returned_payment_fee(conv)
    parts = [
        f"Late fee: {say_money(late, _currency(conv, 'policy_late_payment_fee'))} if a "
        "payment arrives after the due date."
        if late
        else "Late fee: none, we don't charge one.",
        f"Returned payment fee: "
        f"{say_money(returned, _currency(conv, 'policy_returned_payment_fee'))} if a payment "
        "is returned unpaid."
        if returned
        else "Returned payment fee: none, we don't charge one.",
    ]
    return " ".join(parts)


def late_note(conv) -> str:
    """The readback's note for a payment after the due date; '' when there's no late fee."""
    fee = late_payment_fee(conv)
    if not fee:
        return ""
    said = say_money(fee, _currency(conv, "policy_late_payment_fee"))
    return f"Just so you know, that's after your due date, so a late fee of {said} may apply."


_ZONE_NAMES = {
    "America/New_York": "Eastern",
    "America/Detroit": "Eastern",
    "America/Chicago": "Central",
    "America/Denver": "Mountain",
    "America/Phoenix": "Mountain",
    "America/Los_Angeles": "Pacific",
    "America/Anchorage": "Alaska",
    "Pacific/Honolulu": "Hawaii",
}


def processing_line(conv) -> str:
    """When a payment posts ("Payments made before 8 PM Eastern post the same day.")."""
    cutoff = payment_cutoff_time(conv)
    if not cutoff:
        return "Payments post the same day they're made."
    variant = getattr(conv, "variant", None)
    zone = _ZONE_NAMES.get(str(getattr(variant, "timezone", "") or "").strip(), "")
    at = f"{cutoff} {zone}" if zone else cutoff
    return f"Payments made before {at} post the same day; after that, the next business day."


def pending_line(conv) -> str:
    days = pending_clear_days(conv)
    return f"Pending items usually clear within {days} business day{'s' if days != 1 else ''}."


def payment_plan_offer(conv) -> str:
    """What the agent offers a caller who can't pay the whole balance. Paying part of it is a
    supported task, so it is always offered; a payment arrangement is named only when
    `policy_payment_plan_info` says the business offers one."""
    second = (
        "a payment arrangement, which our team sets up"
        if arrangement_info(conv)
        else "our team talking through what support there is"
    )
    return (
        "Acknowledge briefly and kindly that things are tight, without judging or asking why. "
        f"Offer two options in one short question: paying part of the balance today, or {second}. "
        "Don't describe arrangement terms here; give them only if the caller asks."
    )


def payment_plan_line(conv) -> str:
    """The payment-arrangement fact, from `policy_payment_plan_info`; blank means none offered."""
    info = arrangement_info(conv)
    if info:
        return f"Payment arrangements: {info} Our team sets them up."
    return "Payment arrangements: not offered, but our team can talk through what support there is."


def third_party_line(conv) -> str:
    who = third_party_access(conv)
    if not who:
        return "Someone else's account (a parent's, a partner's): THIRD_PARTY."
    return (
        f"Someone else's account (a parent's, a partner's): we allow {who} to use it, after the "
        "same identity check with the account's details. Anyone else, or they can't pass the "
        "check: THIRD_PARTY."
    )


def fraud_open_line(conv, spoken_number: str) -> str:
    """'Our fraud line is open 24 hours a day on ...', or without the hours when they're blank."""
    when = fraud_line_hours(conv)
    if when:
        return f"Our fraud line is open {when} on {spoken_number}."
    return f"Our fraud line is on {spoken_number}."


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
