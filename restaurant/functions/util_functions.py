import functools
import importlib.resources
import math
import re
import warnings
from typing import Any

import requests
from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_timezone
from functions.phone_numbering import PhoneReading
from functions.phone_numbering import validate as read_locally


def looks_like_phone_number(value: str) -> bool:
    """Check if a value could plausibly be a phone number.

    This prevents attempting to validate non-phone values (like emails)
    as phone numbers, which causes API errors.
    """
    if not value:
        return False
    # Phone numbers typically start with + or digits, and contain mostly digits
    # Emails contain @ which phone numbers never do
    if "@" in value:
        return False
    # Remove common phone number formatting characters
    digits_only = re.sub(r"[\s\-\(\)\+.]", "", value)
    # A valid phone number should be mostly digits
    return len(digits_only) >= 7 and digits_only.isdigit()


def usable_caller_id(conv: Conversation) -> str | None:
    """The caller ID, or None when there is none or it can't be a number to look up or text.

    Web chat gives an email address and a withheld number gives "anonymous". Anything else is
    returned as it is, for the validator to check.
    """
    caller_id = conv.state.get("caller_id_number")
    if not caller_id or "@" in str(caller_id) or str(caller_id).lower() == "anonymous":
        return None
    return str(caller_id)


@functools.cache
def _zone_countries() -> dict[str, str]:
    """ISO 3166 country code of each tz database zone name, alias names included.

    From the tzdata package (a dependency of the runtime): zone.tab gives country, coordinates
    and zone; the "L <zone> <alias>" lines of tzdata.zi give the aliases. Zones with no country
    (UTC, Etc/GMT+5) are left out. Read on first use only.
    """
    files = importlib.resources.files("tzdata.zoneinfo")
    countries = {}
    for line in (files / "zone.tab").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            country, _coordinates, zone = line.split("\t")[:3]
            countries[zone] = country
    for line in (files / "tzdata.zi").read_text(encoding="utf-8").splitlines():
        if line.startswith("L "):
            _, zone, alias = line.split()
            # A name zone.tab lists keeps its own country: Europe/Jersey links to London but is JE.
            if zone in countries:
                countries.setdefault(alias, countries[zone])
    return countries


def site_country(conv: Conversation) -> str | None:
    """ISO 3166 code of the country of the site's timezone, e.g. "FR" for Europe/Paris.

    None for a timezone with no country (UTC): the country is then unknown, and nothing
    that depends on it may be guessed.
    """
    return _zone_countries().get(get_timezone(conv).key)


def _phone_digits(phone_number: str) -> str:
    """The number without its formatting, a "00" international prefix written as "+"."""
    number = re.sub(r"[\s\-\(\).]", "", phone_number)
    # "00" is the international dialling prefix: 0044... is +44...
    return re.sub(r"^00", "+", number)


def _reading_key(number: str, regions: set[str] | None) -> str:
    return f"{number}|{','.join(sorted(regions or ()))}"


def _validated(conv: Conversation, number: str, regions: set[str] | None = None):
    """The validator's reading if it accepts the number, else None.

    With no regions it accepts only a "+" number, of any country; with regions it reads a
    national number as a number of one of them. Each number and regions asked is validated once
    per call: the reading (or refusal) is kept in conv.state.phone_validator_readings, and an
    accepted number is also kept under its E.164 form, which is what is saved. Validator errors
    are raised and not kept, and neither is a number read locally (validate_phone_entity), so
    the validator is asked again once it is back.
    """
    readings = conv.state.get("phone_validator_readings")
    readings = dict(readings) if isinstance(readings, dict) else {}
    key = _reading_key(number, regions)
    if key in readings:
        kept = readings[key]
        return PhoneReading(True, **kept) if kept else None
    response = validate_phone_entity(conv, number, regions)
    local = isinstance(response, PhoneReading)
    response = _accepted(conv, number, regions, response)
    if local:
        return response
    if not response:
        readings[key] = None
    elif isinstance(response.message, str):
        kept = {
            "message": response.message,
            "details": dict(response.details)
            if isinstance(response.details, dict)
            else {},
        }
        readings[key] = readings[_reading_key(response.message, None)] = kept
    conv.state.phone_validator_readings = readings
    return response


def _accepted(conv: Conversation, number: str, regions: set[str] | None, response):
    """The validator's response if it accepts the number, else None."""
    details = (response.details if response else None) or {}
    # Booleans only: the number and the validator's reading of it stay out of the logs.
    conv.log.info(
        "Phone validator response",
        national_reading=bool(regions),
        is_valid=bool(response and response.is_valid),
        has_country_code="country_code" in details,
        has_national_number="national_number" in details,
    )
    if not response or not response.is_valid:
        return None
    national_number = details.get("national_number")
    if (
        regions
        and national_number
        and len(str(national_number)) > len(re.sub(r"\D", "", number))
    ):
        # More digits than the caller gave: the validator filled in the area code of a region
        # with only one (671 for Guam before seven digits), which the caller never said.
        conv.log.info("Phone validator reading has digits the caller did not give")
        return None
    return response


# Regions that share a calling code and dialling plan: a national number given at a site in one
# may belong to another (a Jersey mobile in London, a Toronto number in New York), which the
# validator turns down when asked for the site's own region alone.
# US territories are their own regions in the tz database but dial and pay as the US does.
US_TERRITORIES = ("PR", "VI", "GU", "MP", "AS")
_REGION_GROUPS = ({"GB", "GG", "JE", "IM"}, {"US", "CA", *US_TERRITORIES})


def _site_regions(conv: Conversation) -> set[str] | None:
    """Regions a national number given at the site is read in; None if its country is unknown."""
    country = site_country(conv)
    if not country:
        return None
    return next((group for group in _REGION_GROUPS if country in group), {country})


# Calling codes are prefix-free: 1 and 7 are the only one-digit codes, these are the two-digit
# ones, and every other code has three digits.
_TWO_DIGIT_CALLING_CODES = frozenset(
    ["20", "27", "30", "31", "32", "33", "34", "36", "39", "40", "41", "43", "44", "45", "46", "47", "48", "49", "51", "52", "53", "54", "55", "56", "57", "58", "60", "61", "62", "63", "64", "65", "66", "81", "82", "84", "86", "90", "91", "92", "93", "94", "95", "98"]
)


def _caller_id_calling_code(conv: Conversation) -> str | None:
    """Calling code of a "+" caller ID (e.g. "44"), else None.

    Read from the caller ID's own digits rather than asked of the validator, so reading a
    national number costs at most two validator calls: the site's regions, then this code.
    """
    caller_id = conv.state.get("caller_id_number")
    if not caller_id or not looks_like_phone_number(str(caller_id)):
        return None
    number = _phone_digits(str(caller_id))
    if not number.startswith("+"):
        return None
    digits = number[1:]
    if digits[0] in "17":
        return digits[0]
    return digits[:2] if digits[:2] in _TWO_DIGIT_CALLING_CODES else digits[:3]


def is_valid_potential_mobile_number(country_code: int, national_number: str) -> bool:
    """Check if a validated phone number is a mobile number based on country_code and national_number."""
    if not national_number:
        return False

    # Countries where mobile numbers are distinguishable by prefix
    MOBILE_PATTERNS = {
        44: r"^7\d{8,9}$",  # UK: mobiles start with 7
        353: r"^8[3-9]\d{7}$",  # Ireland: mobiles start with 8[3-9]
        61: r"^4\d{8}$",  # Australia: mobiles start with 4
    }

    pattern = MOBILE_PATTERNS.get(country_code)
    if not pattern:
        return True

    return re.match(pattern, national_number) is not None


_VALIDATOR_NOT_ENABLED = (
    "This feature is not enabled for your account. Please contact your admin to opt in."
)


def validate_phone_entity(conv, number: str, regions: set[str] | None = None):
    """The phone validator's response for a number: a "+" number with no regions, a national
    number read as a number of one of the regions.

    Where the validator isn't enabled for the account (Dev and staging, PLG) or can't be
    reached (functions on PLG can't resolve its host), the number is read locally
    (functions.phone_numbering), on any call, live included. Any other validator error is
    raised.
    """
    if regions:
        # The runtime posts entity_config.dict() as JSON, and the model's own validator would
        # make regions a set, which JSON can't encode. The service makes the list a set again.
        config = conv.utils.PhoneNumberConfig.model_construct(regions=sorted(regions))
    else:
        config = conv.utils.PhoneNumberConfig()
    try:
        with warnings.catch_warnings():
            # pydantic warns that regions is a list, not a set, when the runtime serialises it.
            warnings.filterwarnings("ignore", message="Pydantic serializer warnings")
            return conv.utils.validate_entity(number, entity_config=config)
    except (requests.ConnectionError, requests.Timeout) as error:
        # The validator's host can't be resolved or reached. Any other requests error (an
        # error page that isn't JSON, a broken response) is raised as other errors are.
        conv.log.warning("Phone validator unreachable", error_type=type(error).__name__)
        return read_locally(number, regions)
    except NotImplementedError as error:
        if str(error) != _VALIDATOR_NOT_ENABLED:
            raise
        return read_locally(number, regions)


def validate_phone_number(conv: Conversation, phone_number: str) -> Any | None:
    """
    Validate a phone number via the entity validation API.

    A "+" (or "00") number is checked as given. The number saved earlier in the
    call keeps the country code it was saved with. Any other number is national:
    it is read as a number of the site's country (or of a region sharing its
    numbering, e.g. Jersey for a UK site). A number read_phone_number reads back
    is None here: it has to be read back to the caller before it is used, and
    only validate_and_save_phone_number's callers do that.

    Does not save a phone number or establish contact permission (the validator's reading is
    kept for the call, see _validated). Use this for read-only checks (e.g. "is the caller ID
    plausibly usable?"); use validate_and_save_phone_number when the number should actually be
    persisted.

    Returns the validation response (with '.message' as the canonical E.164
    number and '.details' with country_code/national_number) if valid,
    otherwise None. Validator errors are raised.
    """
    response, needs_read_back = read_phone_number(conv, phone_number)
    return None if needs_read_back else response


def read_phone_number(
    conv: Conversation, phone_number: str
) -> tuple[Any | None, bool]:
    """The validator's response, and whether it is read back to the caller before it is used.

    A national number the site's country can't read gets one retry. Eleven or more digits not
    starting with 0 most likely include a country code given without its "+", so they are tried
    as "+" and the digits; fewer are tried with the caller ID's calling code, or, with no "+"
    caller ID or digits that already start with its code, as "+" and the digits. With neither
    able to read it, it is invalid and the caller is asked for it with its country code. A
    number only the retry reads is not one of the site's country, or is one mistyped (a digit
    dropped can still make a valid number abroad), so it is read back to the caller before it
    is used.

    Ten digits or fewer with no leading 0 that the site's country reads, given by a caller whose
    "+" caller ID has another calling code, are tried with the caller ID's code too: many are
    valid in both countries (a New York 718 number is a UK mobile without its 0), and such a
    caller most likely gave theirs as they dial it at home. That reading is used if valid, and
    read back as the retry's is; otherwise the site's reading is.
    """
    if not looks_like_phone_number(phone_number):
        return None, False

    number = _phone_digits(phone_number)
    if number.startswith("+"):
        return _validated(conv, number), False

    saved_country_code = conv.state.get("country_code")
    if saved_country_code and number == str(conv.state.get("phone_number")):
        # The number saved earlier in this call (reused with "-") keeps its own country code.
        return _validated(conv, f"+{saved_country_code}{number}"), False

    regions = _site_regions(conv)
    response = _validated(conv, number, regions) if regions else None
    # A caller from abroad may give their own number as they dial it at home.
    calling_code = _caller_id_calling_code(conv)
    if response:
        # The site's calling code is the one the validator read the number with, so no table of
        # codes is needed, and this is the second and last validator call.
        site_calling_code = str((response.details or {}).get("country_code"))
        if (
            calling_code
            and calling_code != site_calling_code
            and len(number) <= 10
            and not number.startswith("0")
        ):
            caller_reading = _validated(conv, f"+{calling_code}{number}")
            if caller_reading:
                return caller_reading, True
        return response, False
    if len(number) >= 11 and not number.startswith("0"):
        # Retried with the caller ID's code instead, "33 6 12 34 56 78" from a +44 phone was
        # turned down every time the caller gave it.
        number = f"+{number}"
    elif calling_code and not number.startswith(calling_code):
        number = f"+{calling_code}{number}"
    elif number.startswith("0"):
        # A trunk prefix: no country code follows it, and no calling code starts with 0.
        return None, False
    else:
        number = f"+{number}"
    response = _validated(conv, number)
    return response, response is not None


def caller_number_is_usable_for_booking(
    conv: Conversation, caller_number: str, require_mobile: bool = True
) -> bool:
    """Pure read-only check for whether a caller ID can be offered as the
    booking phone number without asking the caller to repeat it.

    Number-driven, whichever site is called: with require_mobile (a contact
    something is texted to, see phone_confirmation_utils.needs_mobile), where
    the number's own country code tells mobiles from landlines (UK, Ireland,
    Australia), the caller ID must be a mobile. Elsewhere (e.g. +1, where they
    can't be told apart) a validated number is enough. require_mobile=False
    only requires a validated number.

    Does not save phone/contact state (only the validator's reading, kept for
    the call) - safe to call speculatively (e.g. to decide which prompt to
    give the caller) before the number is actually collected/confirmed via
    validate_and_save_phone_number.

    Falls back to False (rather than raising) if the validator API errors -
    this is only used to pick which prompt to give, so on doubt we fall back
    to collecting the number manually rather than breaking the turn.
    """
    try:
        response = validate_phone_number(conv, caller_number)
    except Exception as e:
        conv.log.warning(
            "Entity validation API unavailable while checking caller number is usable",
            error_type=type(e).__name__,
        )
        # The text can quote the caller's number: Studio only.
        conv.log.warning(
            "Entity validation API unavailable: details", error=str(e), is_pii=True
        )
        return False
    if not response:
        return False
    details = response.details or {}
    if "country_code" not in details or "national_number" not in details:
        return False

    if not require_mobile:
        return True

    return is_valid_potential_mobile_number(
        int(details["country_code"]), str(details["national_number"])
    )


# Project-specific code calls this.
def normalize_to_e164(conv: Conversation, phone_number: str) -> str | None:
    """The number in E.164 form (e.g. "+447400123456") if the validator accepts it, else None.

    Calls the phone validator, read as validate_phone_number reads a number. A validator error
    is logged and gives None, as an unreadable number does.
    """
    try:
        response = validate_phone_number(conv, phone_number)
    except Exception as e:
        conv.log.warning(
            "Entity validation API unavailable while normalizing a phone number",
            error_type=type(e).__name__,
        )
        # The text can quote the caller's number: Studio only.
        conv.log.warning(
            "Entity validation API unavailable: details", error=str(e), is_pii=True
        )
        return None
    return response.message if response else None


def is_na(conv: Conversation, arg: Any):
    """Check if a value represents a null/not-available value.

    Returns True for:
    - None
    - Empty strings
    - "NA" or "N/A" (case-insensitive)
    - "-" (dash sentinel)
    - -1 (for numeric types)

    Returns False for:
    - Booleans (True or False)
    - Non-empty strings that aren't "NA", "N/A", or "-"
    - Numbers other than -1
    - Other types (dict, list, tuple, set, etc.)
    """
    if arg is None:
        return True
    if isinstance(arg, int) or isinstance(arg, float):
        return arg == -1
    if not isinstance(arg, str):
        return False  # Non-string types (dict, list, tuple, etc.) are not "N/A"
    if not arg:
        return True
    return arg.upper() in ["NA", "N/A"] or arg == "-"


# A held slot's policies that take a card hold or payment, whose link goes out by text.
PAYMENT_POLICIES = frozenset({"Hold", "Deposit", "Prepayment"})

CURRENCY_NAMES = {
    "USD": "dollars",
    "CAD": "dollars",
    "AUD": "dollars",
    "GBP": "pounds",
    "EUR": "euros",
}

# Minor units per unit when OpenTable leaves the denominator out: 100 in every currency above.
DEFAULT_CURRENCY_DENOMINATOR = 100

# The euro area, then the states that use the euro by agreement.
_EURO_COUNTRIES = (
    "AT BE BG CY DE EE ES FI FR GR HR IE IT LT LU LV MT NL PT SI SK AD MC SM VA"
)

# Country of the site's timezone -> its currency. The Crown dependencies use the pound.
SITE_CURRENCIES = {
    "GB": "GBP",
    "JE": "GBP",
    "GG": "GBP",
    "IM": "GBP",
    "US": "USD",
    **dict.fromkeys(US_TERRITORIES, "USD"),
    "CA": "CAD",
    "AU": "AUD",
    **dict.fromkeys(_EURO_COUNTRIES.split(), "EUR"),
}


def get_site_currency(conv: Conversation) -> str | None:
    """ISO code of the site's own currency, from the country of its timezone.

    None (with an error logged) for a country with no currency here: an amount is then not
    quoted, never quoted in another country's currency.
    """
    country = site_country(conv)
    currency = SITE_CURRENCIES.get(country)
    if currency is None:
        conv.log.error(
            "No currency known for the site's country; amounts without one are not quoted",
            country=country,
            variant=conv.variant_name,
        )
    return currency


def spoken_amount(minor_units, denominator, currency_code) -> str:
    """An amount in minor units as it is said aloud, e.g. (2550, 100, "GBP") -> "25.50 pounds".

    Whole amounts drop the decimals; a currency with no spoken name keeps its code.
    """
    amount = minor_units / denominator
    name = CURRENCY_NAMES.get(currency_code, currency_code)
    if amount.is_integer():
        return f"{int(amount)} {name}"
    return f"{amount:.{int(math.log10(denominator))}f} {name}"


def spoken_policy_amount(total, per_person, denominator, currency_code) -> str:
    """A deposit or no-show fee as quoted: the booking's total, then the per-person amount
    when it is charged per guest, e.g. "90 pounds (45 pounds per person)".
    """
    spoken = spoken_amount(total, denominator, currency_code)
    if per_person is None or per_person == total:
        return spoken
    return (
        f"{spoken} ({spoken_amount(per_person, denominator, currency_code)} per person)"
    )


# Letters (accented ones too, e.g. "J O S É") and apostrophes, separated by spaces/dashes/commas/dots.
# The model passes the letters themselves: a double letter twice, an apostrophe as '.
_LETTER = r"(?:[^\W\d_]|')"
_SPELLING_PATTERN = re.compile(rf"^{_LETTER}(?:[\s,.\-]+{_LETTER})*$")


def _split_apostrophes(value: Any) -> str:
    # "O'S U L L I V A N" -> "O ' S U L L I V A N", so the apostrophe is its own letter.
    return str(value).replace("\u2019", "'").replace("'", " ' ")


def is_name_spelling(value: Any) -> bool:
    return bool(_SPELLING_PATTERN.match(_split_apostrophes(value).strip()))


def spelling_to_name(spelling: str) -> str:
    tokens = [
        t
        for t in re.split(r"[\s,.\-]+", _split_apostrophes(spelling).strip().upper())
        if t
    ]
    name = "".join(tokens).capitalize()
    # O'Sullivan, D'Arcy: a one-letter prefix before an apostrophe starts a capitalised part.
    name = re.sub(
        r"^([A-Z])'([a-z])", lambda m: f"{m.group(1)}'{m.group(2).upper()}", name
    )
    # McConnell, McDonald: "Mc" always starts a capitalised part.
    return re.sub(r"^Mc([a-z])", lambda m: f"Mc{m.group(1).upper()}", name)


def unspelled_name_parts(first_spelling: str, last_spelling: str) -> list[str]:
    """Parts passed as whole words instead of letters; last_spelling '-' (no surname) is allowed."""
    return [
        part
        for part, value in (("first", first_spelling), ("last", last_spelling))
        if not is_name_spelling(value)
        and not (part == "last" and str(value).strip() == "-")
    ]


def unspelled_name_message(parts: list[str]) -> str:
    return (
        f"The {' and '.join(parts)} name was not passed as a letter-by-letter spelling. "
        "Pass each name as its letters separated by spaces (e.g. 'J O H N'), a double letter twice "
        "(E E) and an apostrophe as '. If the caller spelled it, use their letters. If not, ask "
        "them to spell it, or, if you worked the spelling out yourself, read the full spelling back "
        "and wait for a yes. Then call again."
    )


@func_description(
    "Don't ever call this function. This is meant for importing function only."
)
def util_functions(conv: Conversation):
    # Add your function definition here.
    # You can optionally return a string that will be fed back to the LLM.
    pass


# Valid table types constant - shared across booking functions
valid_table_types = {"default", "outdoor", "highTop", "bar", "counter"}

# Each table type as a caller hears it. Tool results name seating this way, and the
# booking tools take either this or the OpenTable value.
SPOKEN_TABLE_TYPES = {
    "default": "standard",
    "highTop": "high-top",
    "outdoor": "outdoor",
    "bar": "bar",
    "counter": "counter",
}
_TABLE_TYPE_BY_KEY = {
    re.sub(r"[\W_]", "", name).lower(): table_type
    for table_type, spoken in SPOKEN_TABLE_TYPES.items()
    for name in (table_type, spoken)
}


def table_type_value(value: Any) -> Any:
    """The OpenTable table type for a spoken or raw seating name; anything else unchanged."""
    if not isinstance(value, str):
        return value
    return _TABLE_TYPE_BY_KEY.get(re.sub(r"[\W_]", "", value).lower(), value)


def spoken_table_type(value: Any) -> Any:
    """A table type as said to a caller: "highTop" is "high-top", "default" is "standard"."""
    return SPOKEN_TABLE_TYPES.get(table_type_value(value), value)
