"""Caller identity verification (ID&V): the shared pattern for the onboarding templates.

Two strengths:
- LAX: the caller ID (ANI) matches an account, or the caller gives the phone
  number on the account plus the account holder's name. For low-risk tasks:
  bookings, order status, field service visits.
- STRICT: phone number + date of birth + member/account ID, all three matching
  one account. For personal data and money: healthcare, banking, cards.

Everything that decides the outcome lives here, in code: format checks,
matching, retry limits and the fail path. The model works out what the caller
said and passes structured values (a phone number as digits or E.164, a date of
birth as YYYY-MM-DD, a member ID as letters and digits, a yes as a boolean);
code never reads the caller's words. The model then says what the result tells
it to. A template wires this up with
one tool (verify_caller) and one gate (require) - see IDNV_PATTERN.md.

The ID&V phone number is only used to find the record, so it is never read
back: a misheard digit shows up as a miss, and the retry asks for it again.
The number the caller is calling from is never said either; the caller is
asked whether it's the one on their account, and a yes uses it.

State lives in conv.state.idnv (a dict), so it survives across turns and flows.
Nothing here ever returns the account holder's details to the model before the
caller is verified, and a failure never says which detail was wrong (strict).

Copy this file unchanged into a template's functions/ folder. Per-template
choices (which lookup to call, what to say on success, where the fail path
transfers to, the caller-ID question's wording) belong in the template's
verify_caller tool, not here.
"""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime

import requests
from _gen import *  # <AUTO GENERATED>
from functions.phone_numbering import validate as read_locally

LAX = "lax"
STRICT = "strict"

# Limits. A template may pass its own to verify_lax / verify_strict.
MAX_MISMATCHES = 2  # identity checks that fail before the fail path
MAX_NOT_FOUND = 2  # phone numbers with no account before the fail path (lax)
MAX_UNCLEAR = 3  # unusable phone numbers (too short, garbled) before the fail path

VERIFY_FLOW = "verify_caller"
VERIFY_TOOL = "verify_caller"

# The default caller-ID question. A template passes its own wording as
# caller_id_question to require / verify_lax / verify_strict.
CALLER_ID_QUESTION = "Is the number you're calling from the one on your account?"
NOT_FOUND_QUESTION = "Could you say it again for me, or is it under a different one?"
MISMATCH_LINE = (
    "I'm sorry, those details don't match what we have. Could you say the phone number on "
    "your account again for me, or is it under a different one?"
)

# Every return that needs another answer from the caller ends with this, so the
# model passes the next answer to the tool (Dialog-RSN-1 won't repeat a lookup
# on its own after a miss).
CALL_AGAIN = f"Then call {VERIFY_TOOL} again with whatever they say, even if it's the same as before."
# How a yes to a question about a number reaches the tool. An acknowledgement
# answers the question, so it counts as agreement.
YES_TO_NUMBER = (
    'A yes or an acknowledgement ("okay", "sure", "yeah") means it is: pass '
    "phone_confirmed='true' and no phone number."
)


def _again(say: str, label: str = "", attempt: int = 0, limit: int = 0) -> str:
    head = f"{label} (attempt {attempt} of {limit}): " if label else ""
    return f"{head}{say} {CALL_AGAIN}"


FAILED_REASON_MISMATCH = "IDNV_FAILED"
FAILED_REASON_NOT_FOUND = "IDNV_ACCOUNT_NOT_FOUND"
FAILED_REASON_UNCLEAR = "IDNV_PHONE_NOT_CAPTURED"
FAILED_REASON_DECLINED = "IDNV_DECLINED"


@func_description("[UTIL] Caller ID&V helpers, not callable directly")
def idnv(conv: Conversation):
    return "ID&V utility module."


# --- Result -----------------------------------------------------------------


@dataclass
class Result:
    """What happened, and what the agent should do next.

    outcome:
      verified   the caller is verified (customer holds the matched record)
      need       something is still missing (see missing); `say` asks for it
      retry      a check failed but attempts remain; `say` asks again
      read_back  the member ID is read back before the final check (only with
                 read_back_member_id); `say` gives the readback
      failed     limits reached or the caller can't/won't verify; transfer
    """

    outcome: str
    say: str = ""
    missing: list = field(default_factory=list)
    customer: dict | None = None
    handoff_reason: str = ""

    @property
    def verified(self) -> bool:
        return self.outcome == "verified"

    @property
    def failed(self) -> bool:
        return self.outcome == "failed"


# --- State ------------------------------------------------------------------


def _fresh() -> dict:
    return {
        "status": "unverified",  # unverified | verified | failed
        "strength": "",
        "method": "",
        "customer": None,
        "phone": "",
        "name": "",
        "dob": "",
        "member_id": "",
        "mismatches": 0,
        "not_found": 0,
        "unclear": 0,
        "missed_numbers": [],
        "tried": [],  # digests of every attempt counted, so a repeat counts once
        "calls": {},  # failed checks per kind, repeats included, for the cap
        "caller_id": "",  # usable caller ID, never returned to the model
        "caller_id_read": False,  # whether the caller ID has been through read_phone
        "caller_id_matches": None,  # records on the caller ID, from match_ani
        "caller_id_offered": False,
        "pending": "",  # what a yes about a number means: caller_id | previous
        "previous_phone": "",  # the number before a miss, for "it's the same one"
        "question": "",  # the last question a yes answers
        "id_read_back": "",
        "resume": "",
    }


def state(conv) -> dict:
    current = conv.state.idnv
    if not isinstance(current, dict):
        current = _fresh()
        conv.state.idnv = current
    for key, value in _fresh().items():
        current.setdefault(key, value)
    return current


def _save(conv, s: dict) -> None:
    conv.state.idnv = s


def is_verified(conv, strength: str = LAX) -> bool:
    s = state(conv)
    if s["status"] != "verified":
        return False
    return strength == LAX or s["strength"] == STRICT


def has_failed(conv) -> bool:
    return state(conv)["status"] == "failed"


def customer(conv) -> dict | None:
    """The verified account holder's record, or None."""
    s = state(conv)
    return s["customer"] if s["status"] == "verified" else None


# --- Normalisers ------------------------------------------------------------
#
# The model works out what the caller said and passes structured values: a
# phone number as digits or E.164, a date of birth as YYYY-MM-DD, a member ID as
# the letters and digits said. Code only strips formatting and checks the value.

_PHONE_FORMATTING = str.maketrans("", "", " -().")


def _phone_text(value) -> str:
    """The value with formatting stripped (spaces, dashes, brackets, dots); a leading
    "+" stays. '' unless what's left is digits, with or without that "+"."""
    text = str(value or "").strip().translate(_PHONE_FORMATTING)
    rest = text.removeprefix("+")
    return text if rest and rest.isascii() and rest.isdigit() else ""


def normalize_phone(value) -> str:
    """A number given as digits or E.164, in the form records and state keep it, by
    format alone; '' if it isn't digits or E.164. Use read_phone for a number a
    caller gives or for caller ID: this is for numbers already in that form (state,
    mock records) and for testing on an account without the phone validator.

    A US number drops its leading 1. An international number ("+" or "00" before
    the country code) keeps that as a leading "00" so it can't be mistaken for a US
    number with extra digits; a US (+1) number takes its ten digit form and a UK
    (+44) number its 0 form, so either way of giving a number finds the same
    record."""
    text = _phone_text(value)
    if text.startswith("+") or text.startswith("00"):
        digits = text.removeprefix("+").removeprefix("00")
        if len(digits) == 11 and digits.startswith("1"):
            return digits[1:]
        if digits.startswith("44"):
            national = digits[2:].removeprefix("0")  # "+44 (0) 7700..." keeps one 0
            if len(national) in (9, 10):
                return "0" + national
        return "00" + digits
    if len(text) == 11 and text.startswith("1"):
        return text[1:]
    return text


def is_valid_phone(digits: str) -> bool:
    """A full number, as normalize_phone gives it: US (ten digits, not starting 0 or
    1), UK national (a leading 0 then nine or ten digits), or international ("00",
    then a country code and number of 8 to 15 digits). Anything else, such as a US
    number with an extension, is asked for again."""
    if not (digits.isascii() and digits.isdigit()):
        return False
    if digits.startswith("00"):
        rest = digits[2:]
        # US (+1) and UK (+44) numbers of the right length already took their
        # national forms; what's left of those is a wrong length.
        return (
            8 <= len(rest) <= 15 and rest[0] not in "01" and not rest.startswith("44")
        )
    if digits.startswith("0"):
        return len(digits) in (10, 11)
    return len(digits) == 10 and not digits.startswith("1")


def to_e164(digits: str) -> str:
    """A full number from normalize_phone in +E.164 form for sending a text; '' if
    it isn't one. A national number with a leading 0 is taken as UK."""
    if not is_valid_phone(digits):
        return ""
    if digits.startswith("00"):
        return "+" + digits[2:]
    if digits.startswith("0"):
        return "+44" + digits[1:]
    return "+1" + digits


# --- Phone validator ----------------------------------------------------------

# What the runtime raises where the account has no validator: the Dev and staging
# clusters, and PLG.
NO_VALIDATOR = (
    "This feature is not enabled for your account. Please contact your admin to opt in."
)
# A number given without its country code is taken to be from where the business
# is, read from the variant's timezone as Restaurant does.
_TIMEZONE_REGIONS = (
    ("Europe/London", "GB"),
    ("Europe/Belfast", "GB"),
    ("Europe/Dublin", "IE"),
    ("Australia/", "AU"),
    ("America/", "US"),
    ("US/", "US"),
    ("Canada/", "CA"),
    ("Pacific/Honolulu", "US"),
)


def phone_regions(conv) -> set[str]:
    """The region a number without a country code is from: the variant's timezone;
    US when it isn't set or isn't listed."""
    variant = getattr(conv, "variant", None)
    zone = str(getattr(variant, "timezone", "") or "") if variant else ""
    for prefix, region in _TIMEZONE_REGIONS:
        if zone.startswith(prefix):
            return {region}
    return {"US"}


def _for_validator(value) -> str:
    """What the validator is given: the number as it arrived, formatting stripped,
    with "+" in front when it came with "+" or "00" before the country code; '' if
    it isn't digits or E.164. The validator reads the rest."""
    text = _phone_text(value)
    if text.startswith("00"):
        return "+" + text[2:]
    return text


# A template takes a tester's number from either side of the Irish Sea until go-live: a UK
# business also accepts an Irish number, and an Irish one a UK number. The validator still
# reads a number without a country code only as a number of the region it belongs to.
_ALSO_ACCEPTED = {"GB": {"IE"}, "IE": {"GB"}}


def accepted_regions(conv) -> list[str]:
    """The regions a caller's number may be from: the business's (phone_regions), and the
    neighbour _ALSO_ACCEPTED gives it."""
    regions = set(phone_regions(conv))
    for region in list(regions):
        regions |= _ALSO_ACCEPTED.get(region, set())
    return sorted(regions)


# A number said without its country code that isn't one of the business's is also read as a UK
# one when it is a UK mobile (071-075, 077-079), so a UK mobile works on a US template. Not any
# 0 number: a US number said with a stray 0 ("0 201 555 0123") would read as a London one, and
# premium-rate 09 and personal 070 numbers would pass. 076 is pagers.
_NATIONAL_FALLBACK = ("GB",)
_UK_MOBILE = re.compile(r"07[1-57-9]")


def _region_lists(conv, number: str) -> list[list[str]]:
    """The regions the validator reads a number with, in turn, until one reads it: none for
    a "+" number, which is read as any country's; for a national number, accepted_regions,
    then _NATIONAL_FALLBACK when it is a UK mobile (_UK_MOBILE)."""
    if number.startswith("+"):
        return [[]]
    regions = accepted_regions(conv)
    fallback = [region for region in _NATIONAL_FALLBACK if region not in regions]
    return [regions] + ([fallback] if fallback and _UK_MOBILE.match(number) else [])


def _validate(conv, number: str, regions: list[str]):
    if not regions:
        return conv.utils.validate_entity(
            number, entity_config=conv.utils.PhoneNumberConfig()
        )
    config = conv.utils.PhoneNumberConfig(regions=regions)
    # The runtime posts entity_config.dict() as JSON, and the config turns regions into a set,
    # which JSON can't encode: a TypeError, and every number read as not a full one. The list
    # goes back on after construction, which the config doesn't re-validate.
    config.regions = list(regions)
    return conv.utils.validate_entity(number, entity_config=config)


def _from_validated(response) -> str:
    """The validator's answer in the form records and state keep numbers in: ten
    digits for +1, the 0 form for +44, and "00" then the country code for any other;
    '' if it isn't a valid number."""
    if not getattr(response, "is_valid", False):
        return ""
    details = getattr(response, "details", None) or {}
    code = str(details.get("country_code") or "")
    national = str(details.get("national_number") or "")
    if not (code.isdigit() and national.isdigit()):
        return ""
    if code == "1":
        return national
    if code == "44":
        return "0" + national
    return "00" + code + national


def read_phone(conv, value) -> str:
    """A number the model passed (digits or E.164), or the caller ID as it arrived,
    checked by the platform's phone validator (conv.utils.validate_entity) and in
    the form records are kept in; '' if it isn't a full number.

    A "+" or "00" number is read as a number of any country. A number without its
    country code is read as one of the business's (accepted_regions) and, if it isn't
    one and is a UK mobile, as a UK one (_NATIONAL_FALLBACK).

    Where the validator isn't enabled (Dev and staging, PLG) or can't be reached
    (functions on PLG can't resolve its host), the number is read locally
    (functions.phone_numbering), on any call, live included. Any other validator
    failure never counts the number as valid."""
    number = _for_validator(value)
    if not number:
        return ""
    for regions in _region_lists(conv, number):
        digits = _read(conv, number, regions)
        if digits is None:
            return ""
        if digits:
            return digits
    return ""


def _read(conv, number: str, regions: list[str]) -> str | None:
    """The number read with these regions (see _validate), in the form records are kept
    in; '' if it isn't one of theirs, None if the validator failed."""
    try:
        return _from_validated(_validate(conv, number, regions))
    except NotImplementedError as error:
        if str(error) != NO_VALIDATOR:
            conv.log.warning(
                "Phone validator unavailable", error_type=type(error).__name__
            )
            return None
        return _from_validated(read_locally(number, regions))
    except (requests.ConnectionError, requests.Timeout) as error:
        # The validator's host can't be resolved or reached. Any other requests error (an
        # error page that isn't JSON, a broken response) is a validator failure.
        conv.log.warning("Phone validator unreachable", error_type=type(error).__name__)
        return _from_validated(read_locally(number, regions))
    except Exception as error:
        conv.log.warning("Phone validator unavailable", error_type=type(error).__name__)
        return None


def validate_phone(conv, value) -> bool:
    """Whether read_phone accepts the number: digits or E.164 the platform's phone
    validator says is a full number."""
    return is_valid_phone(read_phone(conv, value))


_NAME_NOISE = {"mr", "mrs", "ms", "miss", "dr", "jr", "sr", "ii", "iii", "iv"}


def _name_tokens(value) -> list[str]:
    words = re.findall(r"[a-z]+", str(value or "").lower().replace("'", ""))
    return [w for w in words if w not in _NAME_NOISE]


def _similarity(a: str, b: str) -> float:
    """1 - normalised Levenshtein distance."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return 1 - prev[-1] / max(len(a), len(b))


def name_matches(said: str, first_name: str, last_name: str) -> bool:
    """The surname must match (allowing for transcription slips); a first name,
    if given, must match too. 'Smith', 'John Smith' and 'Jon Smyth' all match
    John Smith; 'John Smithers' and 'Jane Smith' do not."""
    tokens = _name_tokens(said)
    last = "".join(_name_tokens(last_name))
    first = "".join(_name_tokens(first_name))
    if not tokens or not last:
        return False
    surname_ok = (
        _similarity(tokens[-1], last) >= 0.75
        or _similarity("".join(tokens), last) >= 0.75
    )
    if not surname_ok:
        return False
    if len(tokens) == 1 or not first:
        return True
    return _similarity(tokens[0], first) >= 0.75


def normalize_dob(value) -> str:
    """Date of birth as YYYY-MM-DD, passed that way; '' if it isn't a real
    date in that form, or is in the future or before 1900."""
    text = str(value or "").strip()
    if len(text) != 10 or not text.isascii():
        return ""
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return ""
    if not 1900 <= parsed.year or parsed.date() > datetime.now().date():
        return ""
    return text


def normalize_id(value) -> str:
    """Member/account IDs as passed: letters and digits, case-insensitive.
    Spaces and dashes are stripped; '' if anything else is left."""
    text = str(value or "").replace(" ", "").replace("-", "").upper()
    return text if text.isascii() and text.isalnum() else ""


_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def _split(digits: str, sizes: tuple[int, ...]) -> list[str]:
    groups, start = [], 0
    for size in sizes:
        groups.append(digits[start : start + size])
        start += size
    return groups + [digits[start:]]


def spell_phone(digits: str) -> str:
    """'2015550123' -> 'two zero one, five five five, zero one two three'. A UK
    number is grouped as it's usually said ('07700 900 123', '0161 496 000'), and an
    international one starts with "plus"."""
    prefix = ""
    if digits.startswith("00"):
        prefix, digits = "plus ", digits[2:]
        groups = _split(digits, (3, 3, 3, 3))
    elif digits.startswith("0"):
        groups = _split(digits, (5, 3) if len(digits) == 11 else (4, 3))
    elif len(digits) == 10:
        groups = _split(digits, (3, 3))
    else:
        groups = [digits]
    return prefix + ", ".join(" ".join(_WORDS[int(d)] for d in g) for g in groups if g)


def spell_id(value) -> str:
    """'58204452' -> 'five eight two zero, four four five two'. Groups of four;
    letters are said as letters."""
    chars = normalize_id(value)
    groups = [chars[i : i + 4] for i in range(0, len(chars), 4)]
    return ", ".join(
        " ".join(_WORDS[int(c)] if c.isdigit() else c for c in g) for g in groups
    )


# --- Caller ID --------------------------------------------------------------


def _caller_id(conv, s) -> str:
    """The usable caller ID (see read_phone), or ''. Read once per call; never
    returned to the model."""
    if not s.get("caller_id_read"):
        digits = read_phone(conv, getattr(conv, "caller_number", "") or "")
        s.update(
            caller_id=digits if is_valid_phone(digits) else "", caller_id_read=True
        )
        _save(conv, s)
    return s["caller_id"]


def match_ani(conv, caller_number, lookup) -> bool:
    """Lax verification from the caller ID alone. Call once from start_function.

    Verifies only when the phone validator accepts the number (read_phone) and
    exactly one account is on it; a shared number (several accounts) still needs a name, and the caller
    is asked whether the number they're calling from is the one on the account.
    """
    s = state(conv)
    digits = read_phone(conv, caller_number)
    s["caller_id_read"] = True
    if not is_valid_phone(digits):
        _save(conv, s)
        return False
    s["caller_id"] = digits
    _save(conv, s)
    try:
        customers = lookup(digits) or []
    except Exception as e:  # a lookup failure must never break call start
        conv.log.warning("ID&V caller ID lookup failed", error=str(e))
        return False
    s["caller_id_matches"] = len(customers)
    _save(conv, s)
    if len(customers) != 1:
        return False
    s.update(status="verified", strength=LAX, method="caller_id", customer=customers[0])
    s["phone"] = digits
    _save(conv, s)
    conv.write_metric("IDNV_SUCCESS", "caller_id")
    return True


def _offers_caller_id(conv, s, strength: str) -> bool:
    """Whether to ask if the number they're calling from is the one on the
    account: a usable caller ID, not asked yet, no phone number given. Lax asks
    only when the caller ID matched records (one record already verified at call
    start); strict asks whenever the caller ID is usable, since the date of
    birth and ID must still match."""
    if s["phone"] or s["caller_id_offered"] or not _caller_id(conv, s):
        return False
    return strength == STRICT or bool(s.get("caller_id_matches"))


def _ask_caller_id(conv, s, question: str) -> str:
    question = question or CALLER_ID_QUESTION
    s.update(caller_id_offered=True, pending="caller_id")
    _asked(conv, s, question)
    return _again(
        f'Ask: "{question}" Never say the number. {YES_TO_NUMBER} If they give another number, '
        "pass that. If they say no, ask for the phone number on their account."
    )


# --- Questions ---------------------------------------------------------------


def _asked(conv, s, question: str) -> None:
    """Remember the question a yes would answer."""
    s["question"] = question
    _save(conv, s)


# --- Verification -----------------------------------------------------------


def _fail(conv, s, reason: str) -> Result:
    s["status"] = "failed"
    _save(conv, s)
    conv.write_metric("IDNV_FAILED", reason)
    return Result("failed", handoff_reason=reason)


def _verified(conv, s, record: dict, strength: str, method: str) -> Result:
    s.update(status="verified", strength=strength, method=method, customer=record)
    _save(conv, s)
    conv.write_metric("IDNV_SUCCESS", method)
    return Result("verified", customer=record)


def _cannot_verify_reason(s) -> str:
    """Why a caller who can't give anything else fails: after a number with no account,
    not found; after details that didn't match, a mismatch; otherwise declined."""
    if s["not_found"]:
        return FAILED_REASON_NOT_FOUND
    return FAILED_REASON_MISMATCH if s["mismatches"] else FAILED_REASON_DECLINED


def _first_try(s, kind: str, *values) -> bool:
    """Record a failed check of `kind`; False if the same values were tried before. Attempts
    are distinct values, so a repeated tool call doesn't use one up; every call still counts
    toward _out_of_tries' cap, so a caller who repeats the same details reaches the end."""
    calls = dict(s.get("calls") or {})
    calls[kind] = calls.get(kind, 0) + 1
    s["calls"] = calls
    key = hashlib.sha256("|".join(str(v) for v in values).encode()).hexdigest()[:16]
    tried = list(s.get("tried") or [])
    if key in tried:
        return False
    s["tried"] = tried + [key]
    return True


def _out_of_tries(s, kind: str, attempts: int, limit: int, ahead: int = 0) -> bool:
    """The limit on distinct attempts, or twice the limit on calls, is reached (with `ahead`
    more failed calls)."""
    calls = (s.get("calls") or {}).get(kind, 0)
    return attempts + ahead >= limit or calls + ahead >= 2 * limit


# Said when the same details come back: they aren't counted again, so the caller who has
# nothing else is the way out.
REPEAT_LINE = (
    f" These are the details already tried: if the caller has nothing different, call "
    f"{VERIFY_TOOL} with caller_cannot_verify='true'."
)


def _take_phone(conv, s, phone, max_unclear: int, agreed: bool) -> Result | None:
    """Store a newly given phone number. Returns a Result when the caller has to
    be asked again (or the limit is hit), None otherwise.

    With no number given, a yes (agreed) to the pending question uses the caller
    ID or the number given before; it is never read back."""
    if not str(phone or "").strip():
        if not s["pending"]:
            return None
        if agreed:
            number = (
                _caller_id(conv, s)
                if s["pending"] == "caller_id"
                else s["previous_phone"]
            )
            s.update(phone=number, pending="")
        elif s["pending"] == "caller_id":
            s["pending"] = ""  # not the number they're calling from
        _save(conv, s)
        return None
    if not normalize_phone(phone):
        # Not digits or E.164: the value is wrong, not the caller, so it isn't an attempt.
        return Result(
            "need",
            missing=["phone"],
            say=_again(
                "Pass the phone number as digits or E.164, like 2015550123 or +12015550123, "
                "never as words. If the caller hasn't said the number yet, ask for it."
            ),
        )
    digits = read_phone(conv, phone)
    if not is_valid_phone(digits):
        again = not _first_try(s, "unclear", "unclear", re.sub(r"\D", "", str(phone)))
        if not again:
            s["unclear"] += 1
        _save(conv, s)
        if _out_of_tries(s, "unclear", s["unclear"], max_unclear):
            return _fail(conv, s, FAILED_REASON_UNCLEAR)
        return Result(
            "retry",
            missing=["phone"],
            say=_again(
                "That wasn't a full phone number. Say: \"Sorry, I didn't catch all of that. "
                'Could you say the full number again for me?" Never repeat the digits they said.'
                + (
                    REPEAT_LINE
                    if again
                    else f" If they can't give the full number, call {VERIFY_TOOL} with "
                    "caller_cannot_verify='true'."
                ),
                "NOT A FULL NUMBER",
                s["unclear"],
                max_unclear,
            ),
        )
    s.update(phone=digits, pending="")
    _save(conv, s)
    return None


def _lookup(conv, s, lookup) -> list[dict]:
    try:
        return list(lookup(s["phone"]) or [])
    except Exception as e:
        conv.log.error("ID&V lookup failed", error=str(e))
        raise


def _not_found(conv, s, max_not_found: int) -> Result:
    """No account on this number (lax): counted, and the caller is asked to say
    it again or give another. The number is never read back."""
    missed = s.get("missed_numbers", [])
    again = s["phone"] in missed
    calls = dict(s.get("calls") or {})
    calls["not_found"] = calls.get("not_found", 0) + 1
    s["calls"] = calls
    if not again:
        s["not_found"] += 1
        s["missed_numbers"] = missed + [s["phone"]]
    s.update(previous_phone=s["phone"], phone="", pending="previous")
    _save(conv, s)
    if _out_of_tries(s, "not_found", s["not_found"], max_not_found):
        return _fail(conv, s, FAILED_REASON_NOT_FOUND)
    _asked(conv, s, NOT_FOUND_QUESTION)
    return Result(
        "retry",
        missing=["phone"],
        say=_again(
            "Nothing is under that number. Say you can't find one under that number, then ask: "
            f'"{NOT_FOUND_QUESTION}" Never read the number back. If they say it\'s the same '
            "number, pass phone_confirmed='true' and no phone number. If they say there isn't "
            f"another one, call {VERIFY_TOOL} with caller_cannot_verify='true'."
            + (
                " It's the number already tried: if they've confirmed it and have no other, "
                f"call {VERIFY_TOOL} with caller_cannot_verify='true'."
                if again
                else ""
            ),
            "NO ACCOUNT",
            s["not_found"],
            max_not_found,
        ),
    )


def verify_lax(
    conv,
    phone,
    name,
    lookup,
    caller_cannot_verify: bool = False,
    max_mismatches: int = MAX_MISMATCHES,
    max_not_found: int = MAX_NOT_FOUND,
    max_unclear: int = MAX_UNCLEAR,
    phone_confirmed: bool = False,
    caller_id_question: str = "",
) -> Result:
    """Phone number on the account + the account holder's name.

    Call with whatever the caller has given so far; empty strings for the rest.
    lookup(phone_digits) -> list of records with first_name and last_name.
    phone_confirmed: the caller said yes (or "okay") to the number the last
    return asked about - the number they're calling from, or the same one again.
    """
    s = state(conv)
    if s["status"] == "verified":
        return Result("verified", customer=s["customer"])
    if s["status"] == "failed":
        return Result("failed", handoff_reason=FAILED_REASON_MISMATCH)
    if caller_cannot_verify:
        # After a number with no account, "there's no other number" means not found.
        return _fail(conv, s, _cannot_verify_reason(s))

    if str(name or "").strip():
        s["name"] = str(name).strip()
        _save(conv, s)
    retry = _take_phone(conv, s, phone, max_unclear, phone_confirmed)
    if retry:
        return retry

    if not s["phone"]:
        missing = ["phone"] + ([] if s["name"] else ["name"])
        if _offers_caller_id(conv, s, LAX):
            return Result(
                "need", missing=missing, say=_ask_caller_id(conv, s, caller_id_question)
            )
        return Result(
            "need",
            missing=missing,
            say=_again(
                "Ask for the phone number on their account, including the area code."
            ),
        )
    customers = _lookup(conv, s, lookup)
    if not customers:
        return _not_found(conv, s, max_not_found)
    if not s["name"]:
        return Result(
            "need",
            missing=["name"],
            say=_again(
                "Ask for the full name on the account. Don't say whether you found an account "
                "or whose it is."
            ),
        )

    match = next(
        (
            c
            for c in customers
            if name_matches(s["name"], c.get("first_name"), c.get("last_name"))
        ),
        None,
    )
    if match:
        return _verified(conv, s, match, LAX, "phone_and_name")

    again = not _first_try(s, "mismatch", "name", s["phone"], s["name"].casefold())
    if not again:
        s["mismatches"] += 1
    s["name"] = ""
    _save(conv, s)
    if _out_of_tries(s, "mismatch", s["mismatches"], max_mismatches):
        return _fail(conv, s, FAILED_REASON_MISMATCH)
    return Result(
        "retry",
        missing=["name"],
        say=_again(
            "That name doesn't match the account on that number. Kept: the phone number, so "
            "don't ask for it again. Ask again for: the full name the account is under, and "
            "pass only the name they give now. Never say or hint at the name on file."
            + (REPEAT_LINE if again else ""),
            "NOT VERIFIED",
            s["mismatches"],
            max_mismatches,
        ),
    )


def _member_id_read_back(conv, s, agreed: bool) -> Result | None:
    """Before the final strict check (read_back_member_id only): read the member
    ID back. A yes or an acknowledgement confirms it (None: go on to the check);
    a corrected ID is read back in turn."""
    if s["id_read_back"] != s["member_id"]:
        s["id_read_back"] = s["member_id"]
        _asked(conv, s, f"Just to check, that's {spell_id(s['member_id'])}?")
    elif agreed:
        return None
    else:
        _asked(conv, s, s["question"])
    return Result(
        "read_back",
        missing=["member_id"],
        say=(
            f'Read the member ID back: "{s["question"]}" Then wait for their answer. A yes or an '
            'acknowledgement ("okay", "sure", "yeah") confirms it: call '
            f"{VERIFY_TOOL} again with member_id_confirmed='true'. If they correct it, call "
            f"{VERIFY_TOOL} again with the corrected member ID."
        ),
    )


def verify_strict(
    conv,
    phone,
    date_of_birth,
    member_id,
    lookup,
    caller_cannot_verify: bool = False,
    max_mismatches: int = MAX_MISMATCHES,
    max_not_found: int = MAX_NOT_FOUND,
    max_unclear: int = MAX_UNCLEAR,
    phone_confirmed: bool = False,
    caller_id_question: str = "",
    read_back_member_id: bool = False,
    member_id_confirmed: bool = False,
) -> Result:
    """Phone number + date of birth + member/account ID, all on one record.

    lookup(phone_digits) -> list of records with dob (YYYY-MM-DD) and member_id.
    A failed check (a number with no account included) never says which detail
    was wrong, and clears all three, so the retry asks for the phone number,
    then the date of birth and ID.
    phone_confirmed: the caller said yes (or "okay") to the number the last
    return asked about - the number they're calling from, or the same one again.
    read_back_member_id: read the member ID back before the final check, where a
    miss means the fail path; member_id_confirmed is the caller's yes to it.
    max_not_found is unused (a number with no account is a mismatch); it is kept
    so both verify functions take the same limits.
    """
    s = state(conv)
    if is_verified(conv, STRICT):
        return Result("verified", customer=s["customer"])
    if s["status"] == "failed":
        return Result("failed", handoff_reason=FAILED_REASON_MISMATCH)
    if caller_cannot_verify:
        return _fail(conv, s, _cannot_verify_reason(s))

    bad_dob = bad_id = False
    if str(date_of_birth or "").strip():
        dob = normalize_dob(date_of_birth)
        bad_dob = not dob
        if dob:
            s["dob"] = dob
    if str(member_id or "").strip():
        member = normalize_id(member_id)
        bad_id = not member
        if member:
            s["member_id"] = member
    _save(conv, s)
    retry = _take_phone(conv, s, phone, max_unclear, phone_confirmed)
    if retry:
        return retry
    if bad_dob:
        return Result(
            "retry",
            missing=["date_of_birth"],
            say=_again(
                "The date of birth must be a real past date passed as YYYY-MM-DD. Work out the "
                "date from what the caller said and pass it that way. If they didn't give the "
                "day, month and year, ask for their full date of birth."
            ),
        )
    if bad_id:
        return Result(
            "retry",
            missing=["member_id"],
            say=_again(
                "Pass the member ID as the letters and digits the caller said, like AB12345, "
                "never as words. If you didn't catch it, ask them to say it again."
            ),
        )

    missing = [
        k
        for k, v in (
            ("phone", s["phone"]),
            ("date_of_birth", s["dob"]),
            ("member_id", s["member_id"]),
        )
        if not v
    ]
    if missing:
        if missing[0] == "phone" and _offers_caller_id(conv, s, STRICT):
            return Result(
                "need", missing=missing, say=_ask_caller_id(conv, s, caller_id_question)
            )
        labels = {
            "phone": "the phone number on their account",
            "date_of_birth": "their date of birth",
            "member_id": "their member ID",
        }
        return Result(
            "need",
            missing=missing,
            say=_again(f"Ask for {labels[missing[0]]}. Ask for one thing at a time."),
        )

    if read_back_member_id and _out_of_tries(
        s, "mismatch", s["mismatches"], max_mismatches, 1
    ):
        read_back = _member_id_read_back(conv, s, member_id_confirmed)
        if read_back:
            return read_back

    customers = _lookup(conv, s, lookup)
    record = next(
        (
            c
            for c in customers
            if normalize_dob(c.get("dob")) == s["dob"]
            and normalize_id(c.get("member_id")) == s["member_id"]
        ),
        None,
    )
    if record:
        return _verified(conv, s, record, STRICT, "phone_dob_member_id")

    # No account on the number and a wrong detail get the same reply, so it
    # never hints at which detail failed or whether there's an account.
    again = not _first_try(
        s, "mismatch", "strict", s["phone"], s["dob"], s["member_id"]
    )
    if not again:
        s["mismatches"] += 1
    s.update(
        previous_phone=s["phone"],
        phone="",
        dob="",
        member_id="",
        id_read_back="",
        pending="previous",
    )
    _save(conv, s)
    if _out_of_tries(s, "mismatch", s["mismatches"], max_mismatches):
        return _fail(conv, s, FAILED_REASON_MISMATCH)
    _asked(conv, s, MISMATCH_LINE)
    return Result(
        "retry",
        missing=["phone", "date_of_birth", "member_id"],
        say=_again(
            "Those details don't match our records; never say which one, or whether there's an "
            f'account on the number. Say: "{MISMATCH_LINE}" Then ask again for their date of '
            "birth, then their member ID, one at a time. Never read the number back. If they say "
            "it's the same number, pass phone_confirmed='true' and no phone number. Pass only "
            "what they say from now on, never the details they gave before."
            + (REPEAT_LINE if again else ""),
            "NOT VERIFIED",
            s["mismatches"],
            max_mismatches,
        ),
    )


# --- Gate -------------------------------------------------------------------


def require(
    conv,
    resume: str,
    strength: str = LAX,
    verify_flow: str = VERIFY_FLOW,
    caller_id_question: str = "",
):
    """Gate for a task: call it first in the task flow's entry function step (or
    in a global tool, for a task with no flow).

    Returns None when the caller is verified to `strength`, so the task carries
    on. Otherwise sends the caller to the verification flow, remembers what to
    resume afterwards (a flow name, or any key the template's verify_caller
    tool knows), and returns the instruction for the agent's next reply.
    """
    if is_verified(conv, strength):
        return None
    s = state(conv)
    s["resume"] = resume
    _save(conv, s)
    conv.goto_flow(verify_flow)
    head = (
        "Before you can help with this you need to confirm who the caller is. If they already "
        f"gave their phone number or name, call {VERIFY_TOOL} with them now; otherwise "
    )
    if _offers_caller_id(conv, s, strength):
        ask = _ask_caller_id(conv, s, caller_id_question)
        return f"{head}{ask[0].lower()}{ask[1:]}"
    return f"{head}ask for the phone number on their account."


def take_resume(conv) -> str:
    """What to resume after verification (and forget it)."""
    s = state(conv)
    target = s.get("resume") or ""
    s["resume"] = ""
    _save(conv, s)
    return target


def state_line(conv) -> str:
    """One line for the call-state block. Never includes the account holder's details
    before verification."""
    s = state(conv)
    if s["status"] == "verified":
        first = (s["customer"] or {}).get("first_name", "")
        return (
            f"Identity: verified ({s['method'].replace('_', ' ')}), caller is {first}"
        )
    if s["status"] == "failed":
        return "Identity: could not be verified"
    have = [
        label
        for label, key in (
            ("phone", "phone"),
            ("name", "name"),
            ("date of birth", "dob"),
            ("member ID", "member_id"),
        )
        if s.get(key)
    ]
    return "Identity: not verified yet" + (
        f" (have: {', '.join(have)})" if have else ""
    )
