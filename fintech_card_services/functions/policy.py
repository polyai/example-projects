"""The business's card policies: the policy_* variant attributes, read and parsed in one place.

Each policy ships with a template default (config/variant_attributes.yaml, listed in
context/CONTEXT.MD) for the business to confirm in Studio. Parsing never raises: a value that
can't be read logs a warning and uses the built-in default below. A blank value means the
business has no such rule (no contactless cap, no fee, no dispute deadline, nothing excluded),
except where "none" makes no sense (the limit ranges, how long a pending charge takes, the fraud
line's hours, who may act on an account), where blank uses the built-in default.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo

from _gen import *  # <AUTO GENERATED>

# Built-in defaults, the same values the template ships in config/variant_attributes.yaml.
DAILY_SPEND_RANGE = (100.0, 25000.0)
PURCHASE_SPEND_RANGE = (50.0, 10000.0)
CONTACTLESS_CAP = 250.0
DISPUTE_WINDOW_DAYS = 60
PENDING_CLEAR_DAYS = 3
REPLACEMENT_CARD_INFO = "5 to 7 business days"
FOREIGN_TRANSACTION_FEE = "2.5%"
FRAUD_LINE_HOURS = "24/7"
THIRD_PARTY_ACCESS = "the account holder"

_MONEY = r"\$?\s*\d[\d,]*(?:\.\d+)?\s*(?:k\b)?"
_ALWAYS_OPEN = re.compile(
    r"24\s*/\s*7|24\s*hours?|around the clock|always|any time|anytime", re.IGNORECASE
)
_NONE = re.compile(r"^(?:no|none|not needed|not required|n/?a|nothing|-)\.?$", re.IGNORECASE)
_DELIVERY = re.compile(
    r"\d+\s*(?:to|[-‒-—−])\s*\d+\s+(?:business |working )?days"
    r"|\d+\s+(?:business |working )?days?|(?:a|one|\d+)\s+weeks?",
    re.IGNORECASE,
)


@func_description("[UTIL] Card policy helpers, not callable directly")
def policy(conv: Conversation):
    return "Card policy helpers module."


# --- Parsers (never raise) ---------------------------------------------------


def raw(conv, name: str) -> str:
    """The attribute as typed, stripped; '' when blank or missing."""
    try:
        value = getattr(conv.variant, name, "") if conv.variant else ""
    except Exception:
        return ""
    return str(value or "").strip()


def _warn(conv, name: str, value: str, default) -> None:
    try:
        conv.log.warning(
            "Unreadable policy value; using the default", name=name, default=default
        )
    except Exception:
        pass


def parse_money(text) -> float | None:
    """'$250', '250', '1,500.50', '$25k' -> a number of dollars; anything else -> None."""
    s = str(text or "").strip().lower()
    m = re.fullmatch(r"\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(k)?\s*(?:dollars?|usd)?", s)
    if not m:
        return None
    try:
        amount = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return amount * 1000 if m.group(2) else amount


def parse_range(text) -> tuple[float, float] | None:
    """'$100 - $25,000', '100 to 25000', '$50–$10k' -> (low, high); anything else -> None."""
    s = str(text or "").strip()
    m = re.fullmatch(
        rf"(?:from\s+)?({_MONEY})\s*(?:to|[-‒-—−])\s*({_MONEY})\s*(?:dollars?)?",
        s,
        re.IGNORECASE,
    )
    if not m:
        return None
    lo, hi = parse_money(m.group(1)), parse_money(m.group(2))
    if lo is None or hi is None or lo <= 0 or hi < lo:
        return None
    return (lo, hi)


def parse_days(text) -> int | None:
    """'60', '60 days', '2 weeks', '72 hours' -> whole days (hours round up); else None."""
    s = str(text or "").strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(days?|d|weeks?|wks?|hours?|hrs?|h)?", s)
    if not m:
        return None
    n = float(m.group(1))
    unit = m.group(2) or "days"
    if unit.startswith("w"):
        n *= 7
    elif unit.startswith("h"):
        n = -(-n // 24)
    return int(n) if n > 0 else None


def parse_list(text) -> list[str]:
    """One item per line (commas or semicolons also split); bullets and blanks dropped."""
    items = []
    for part in re.split(r"[\n;,]", str(text or "")):
        item = part.strip().lstrip("-*• ").strip()
        if item:
            items.append(item)
    return items


def parse_fee(text) -> str | None:
    """'2.5%', '3 percent', '$5' -> the fee as typed; anything else -> None."""
    s = str(text or "").strip()
    if (
        re.fullmatch(r"\d+(?:\.\d+)?\s*(?:%|percent)", s, re.IGNORECASE)
        or parse_money(s) is not None
    ):
        return s
    return None


# --- Policies ----------------------------------------------------------------


def _range(conv, name: str, default: tuple[float, float]) -> tuple[float, float]:
    value = raw(conv, name)
    if not value:
        return default
    parsed = parse_range(value)
    if parsed is None:
        _warn(conv, name, value, default)
        return default
    return parsed


def daily_spend_range(conv) -> tuple[float, float]:
    """Lowest and highest daily limit the agent sets. Blank: the built-in range."""
    return _range(conv, "policy_daily_spend_range", DAILY_SPEND_RANGE)


def purchase_spend_range(conv) -> tuple[float, float]:
    """Lowest and highest per-purchase limit the agent sets. Blank: the built-in range."""
    return _range(conv, "policy_purchase_spend_range", PURCHASE_SPEND_RANGE)


def contactless_cap(conv) -> float | None:
    """The most one contactless tap can pay, or None when there's no separate cap (blank)."""
    value = raw(conv, "policy_contactless_cap")
    if not value or _NONE.match(value):
        return None
    amount = parse_money(value)
    if amount is None or amount <= 0:
        _warn(conv, "policy_contactless_cap", value, CONTACTLESS_CAP)
        return CONTACTLESS_CAP
    return amount


def dispute_window_days(conv) -> int | None:
    """Days after a charge that it can still be disputed, or None for no deadline (blank)."""
    value = raw(conv, "policy_dispute_window_days")
    if not value or _NONE.match(value):
        return None
    days = parse_days(value)
    if days is None:
        _warn(conv, "policy_dispute_window_days", value, DISPUTE_WINDOW_DAYS)
        return DISPUTE_WINDOW_DAYS
    return days


def pending_clear_days(conv) -> int:
    """How many days a pending charge usually takes to go through. Blank: the built-in default."""
    value = raw(conv, "policy_pending_clear_days")
    if not value:
        return PENDING_CLEAR_DAYS
    days = parse_days(value)
    if days is None:
        _warn(conv, "policy_pending_clear_days", value, PENDING_CLEAR_DAYS)
        return PENDING_CLEAR_DAYS
    return days


def replacement_delivery(conv) -> str:
    """How long a replacement card takes ('5 to 7 business days'), or '' when blank (no time
    is given or guessed)."""
    value = raw(conv, "policy_replacement_card_info")
    if not value:
        return ""
    m = _DELIVERY.search(value)
    if not m:
        _warn(conv, "policy_replacement_card_info", value, REPLACEMENT_CARD_INFO)
        return REPLACEMENT_CARD_INFO
    return m.group(0)


def foreign_transaction_fee(conv) -> str:
    """The fee on purchases abroad as typed ('2.5%', '$5'), or '' for no fee (blank)."""
    value = raw(conv, "policy_foreign_transaction_fee")
    if not value or _NONE.match(value):
        return ""
    fee = parse_fee(value)
    if fee is None:
        _warn(conv, "policy_foreign_transaction_fee", value, FOREIGN_TRANSACTION_FEE)
        return FOREIGN_TRANSACTION_FEE
    return fee


def travel_notice(conv) -> str:
    """'' when no travel notice is needed (blank, 'No', 'Not needed'); otherwise what the
    caller must do, as typed ('Yes' becomes a plain 'let us know before you travel')."""
    value = raw(conv, "policy_travel_notice_required")
    if not value or _NONE.match(value):
        return ""
    if re.fullmatch(r"(?:yes|required|needed)\.?", value, re.IGNORECASE):
        return "let us know before you travel"
    return value.rstrip(".")


def fraud_line_hours(conv) -> str:
    """When the lost, stolen and fraud line is open, as typed. Blank: '24/7'."""
    return raw(conv, "policy_fraud_line_hours") or FRAUD_LINE_HOURS


def fraud_line_always_open(conv) -> bool:
    """True when the fraud line is 24/7, so card-security transfers go through at any hour.
    Any other hours: those transfers follow the variant's opening hours."""
    return bool(_ALWAYS_OPEN.search(fraud_line_hours(conv)))


def services_not_offered(conv) -> list[str]:
    """Requests this line doesn't handle. Blank: none."""
    return parse_list(raw(conv, "policy_services_not_offered"))


def third_party_access(conv) -> str:
    """Who can make changes on an account, as it finishes 'I can only make changes with …'.
    Blank: the account holder (a card line never acts for anyone without that rule)."""
    value = raw(conv, "policy_third_party_access").rstrip(".")
    value = re.sub(r"\s+only$", "", value, flags=re.IGNORECASE)
    if not value:
        return THIRD_PARTY_ACCESS
    if re.match(r"(?:the|an?|any|their|your)\s", value, re.IGNORECASE):
        return value[0].lower() + value[1:]
    return f"the {value[0].lower()}{value[1:]}"


# --- Lines for the agent -----------------------------------------------------


def _money(amount: float) -> str:
    return f"${amount:,.0f}" if float(amount).is_integer() else f"${amount:,.2f}"


def card_facts(conv) -> str:
    """The rules' card-facts line, as plain facts the agent words itself: contactless, use
    abroad and what this line doesn't handle."""
    cap = contactless_cap(conv)
    fee = foreign_transaction_fee(conv)
    notice = travel_notice(conv)
    excluded = services_not_offered(conv)
    parts = [
        f"Contactless: up to {_money(cap)} a tap; over that, insert or swipe the card and use "
        "the PIN."
        if cap
        else "Contactless: no separate limit; the card's own limits apply.",
        f"Foreign transaction fee: {fee} on purchases outside the US."
        if fee
        else "Foreign transaction fee: none.",
        f"Travel notice: {notice}." if notice else "Travel notice: not needed.",
    ]
    if excluded:
        parts.append(
            f"Not handled on this line: {'; '.join(excluded)}. For these, say so and follow the "
            "human help rules."
        )
    return " ".join(parts)


def third_party_line(conv) -> str:
    who = third_party_access(conv)
    return (
        f"I'm sorry, I can only make changes with {who}. If they're with you, I'm happy to speak "
        "to them."
    )


def dispute_window_line(conv) -> str:
    days = dispute_window_days(conv)
    if days is None:
        return "Dispute deadline: none; any charge on the account can be raised."
    return f"Dispute deadline: within {days} days of the charge."


def replacement_line(conv) -> str:
    """'Your new card should arrive in 5 to 7 business days.', or '' when blank."""
    days = replacement_delivery(conv)
    return f"Your new card should arrive in {days}." if days else ""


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
