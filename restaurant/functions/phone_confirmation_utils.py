import re

from _gen import *  # <AUTO GENERATED>
from functions import phone_numbering
from functions.guest_search import (
    clear_guest_identity,
    is_guest_search_enabled,
    run_guest_search,
)
from functions.transfer_call import _transfer_required
from functions.util_functions import (
    PAYMENT_POLICIES,
    _phone_digits,
    caller_number_is_usable_for_booking,
    is_na,
    read_phone_number,
)
from functions.write_confirmation_utils import _conversation_scope, confirmed


@func_description("[UTIL] Code-owned contact source and number readback.")
def phone_confirmation_utils(conv: Conversation):
    pass


# The model passes the number as digits or E.164; spaces, dashes, dots and brackets
# between digits are formatting. Anything else (number words, other text) is refused.
_DIGITS_OR_E164 = re.compile(r"\+?[0-9][0-9\s().-]*")
NOT_DIGITS = (
    "Not saved: pass the phone number as digits or E.164 (for example 2025550123 or "
    "+12025550123), never words. Work the digits out from what the caller said and call again."
)


_E164 = re.compile(r"\+[1-9]\d{7,14}")
INVALID_NUMBER = (
    "It seems like the phone number might be invalid. Ask the user for their number again. "
    "Make sure to ask for the number with the country code included."
)
VALIDATOR_UNAVAILABLE = (
    "We're having trouble validating your phone number right now. Please try again."
)


def _number(conv, value):
    """A "+" (or "00") number in E.164 form, or None. Never calls the phone validator."""
    if not isinstance(value, str):
        return None
    number = _phone_digits(re.sub(r"[,\.]", "", value))
    if not _E164.fullmatch(number):
        return None
    # "+44 (0)7700..." is +44 7700..., as the validator saves it. Read locally, no request.
    reading = phone_numbering.validate(number)
    return reading.message if reading.is_valid else number


def _given_number(conv, value):
    """The E.164 form of a number the caller gave (None when it isn't a valid number), and
    whether only the retry read it.

    A "+" (or "00") number is taken as given; the validator checks it when it is saved. A
    national one is read as util_functions.read_phone_number reads it: in the site's country,
    then once with the caller ID's calling code. A reading only the retry found is read back
    even when it is the caller ID. Validator errors are raised.
    """
    value = re.sub(r"[,\.]", "", value)
    if _phone_digits(value).startswith("+"):
        return _number(conv, value), False
    response, read_back = read_phone_number(conv, value)
    return (_number(conv, response.message) if response else None), read_back


def _selected(conv):
    country = conv.state.get("country_code")
    national = conv.state.get("phone_number")
    return _number(conv, f"+{country}{national}") if country and national else None


def differs_from_saved_contact(conv, phone_number):
    """Whether the caller's latest number is not the one saved. Without digits, or with nothing
    saved yet, there is nothing to compare."""
    digits = re.sub(r"\D", "", str(phone_number)).lstrip("0")
    saved = _selected(conv)
    if not digits or not saved:
        return False
    if _phone_digits(str(phone_number)).startswith("+"):
        return _number(conv, str(phone_number)) != saved
    # A national number has no country code to compare.
    return not saved.endswith(digits)


PHONE_RETRY_LIMIT = 3


def needs_mobile(conv, noun):
    """Whether this contact has to be a mobile, where the number's country tells mobiles from
    landlines: a text, or a booking whose held slot takes a card hold, deposit or prepayment.
    Any other booking, and an inquiry, takes any valid number."""
    return noun == "text" or (
        noun == "booking" and conv.state.get("cancellation_type") in PAYMENT_POLICIES
    )


def _caller_offerable(conv, caller, noun):
    """Whether the caller ID may be offered (or taken on "-") for this contact: the same rule
    the saved number is held to (needs_mobile). A text is checked when it is sent."""
    if not caller or noun == "text":
        return bool(caller)
    return caller_number_is_usable_for_booking(
        conv, caller, require_mobile=needs_mobile(conv, noun)
    )


def _number_word(conv, noun):
    return "mobile number" if needs_mobile(conv, noun) else "phone number"


def trusted_contact(conv):
    scope = _conversation_scope(conv)
    if scope is None:
        return None
    number = _selected(conv)
    if not number:
        return None
    receipt = conv.state.get("restaurant_collected_contact")
    if receipt is not None and (
        not isinstance(receipt, dict) or receipt.get("scope") != scope
    ):
        return None
    if (
        isinstance(receipt, dict)
        and receipt.get("number") == number
        and receipt.get("location") == conv.variant_name
    ):
        return receipt
    caller = _number(conv, conv.caller_number)
    if caller and caller == number:
        return {
            "number": number,
            "source": "caller_id",
            "location": conv.variant_name,
            "scope": scope,
        }
    lookup = conv.state.get("restaurant_lookup_contact")
    if (
        isinstance(lookup, dict)
        and lookup.get("number") == number
        and lookup.get("location") == conv.variant_name
        and lookup.get("scope") == scope
        and isinstance(conv.state.get("bookings"), dict)
        and any(key in conv.state.bookings for key in lookup.get("record_ids", []))
    ):
        return lookup
    return None


def _spoken(number):
    digits = number.lstrip("+")
    country = next(
        (code for code in ("353", "44", "61", "1") if digits.startswith(code)), ""
    )
    national = digits[len(country) :] if country else digits
    groups = (
        [national[:3], national[3:6], national[6:]]
        if len(national) == 10
        else [national]
    )
    names = [
        "zero",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
    ]
    spoken = ", ".join(" ".join(names[int(d)] for d in group) for group in groups)
    if country:
        return (
            "country code " + " ".join(names[int(d)] for d in country) + ", " + spoken
        )
    return "plus " + spoken


def _ask(conv, frame, line, given=None):
    conv.state.restaurant_phone_proposal = {
        "kind": "phone_readback",
        "frame": frame,
        "line": line,
        # The number as the model passed it, so the answer's call reuses this reading.
        "given": given,
    }
    status = (
        "NOT SENT YET: no text has been sent."
        if frame.get("noun") == "text"
        else "NOT SAVED YET: no number is saved."
    )
    return None, (
        f'{status} Read it back. Say: "{line}" Then wait for their answer. '
        "Only a clear yes confirms it: then call this same tool again with the same number and "
        "number_confirmed true. If they say no without another number, call it with "
        "number_declined true. Never pass number_confirmed true before the caller has "
        "confirmed this read-back. If they give a different number, pass that one with "
        "number_confirmed false; it gets its own read-back."
    )


def _authorize(conv, frame):
    # The read-back is used up: another save or text needs a new one.
    conv.state.restaurant_phone_proposal = None
    conv.state.restaurant_phone_authorization = dict(frame)
    return frame["number"], None


def _same_frame(pending, frame):
    return (
        isinstance(pending, dict)
        and isinstance(pending.get("frame"), dict)
        and all(pending["frame"].get(key) == frame[key] for key in frame)
    )


def prepare_contact(
    conv,
    phone_number,
    noun,
    purpose=None,
    number_confirmed=False,
    number_declined=False,
):
    """The number the model passed, once its source is known and, for a new number or a
    text, the caller has confirmed its readback.

    phone_number is N/A (nothing yet), "-" (the caller agreed to the number they are
    calling from) or digits/E.164. number_confirmed is the model's boolean for the
    caller's answer to the readback; true saves only a number this tool has read back (the
    pending proposal), and saving uses that read-back up. Only number_declined withdraws a
    read-back; any other call without a yes gets the same question again. With N/A, a text asks
    about the mobile already confirmed on the call; code picks no other number, and never reads
    the caller's words."""
    scope = _conversation_scope(conv)
    if scope is None:
        conv.state.restaurant_phone_proposal = None
        conv.state.restaurant_phone_authorization = None
        return None, (
            "NOT SAVED: the contact details couldn't be checked. Nothing was saved and no text "
            'was sent. Say: "I cannot use those contact details right now." Then ask if '
            "there's anything else."
        )
    pending = conv.state.get("restaurant_phone_proposal")
    if pending is not None and (
        not isinstance(pending, dict)
        or not isinstance(pending.get("frame"), dict)
        or pending["frame"].get("scope") != scope
    ):
        conv.state.restaurant_phone_proposal = None
        conv.state.restaurant_phone_authorization = None
        return None, (
            "NOT SAVED: the contact details changed; nothing was saved and no text was sent. "
            f'Ask: "What full contact number would you like to use for this {noun}?" and wait '
            "for the answer."
        )
    caller = _number(conv, conv.caller_number)
    known = trusted_contact(conv)
    use_caller = str(phone_number).strip() == "-"
    caller_checked = False
    given = not use_caller and not is_na(conv, phone_number)
    if given and not _DIGITS_OR_E164.fullmatch(str(phone_number).strip()):
        return None, NOT_DIGITS
    digits = re.sub(r"\D", "", str(phone_number)) if given else ""
    if given and not 7 <= len(digits) <= 15:
        recovery = record_phone_validation_error(
            conv, noun, digits, {"type": "error", "reason": "early_validation"}
        )
        if recovery is not None:
            return None, {"type": "transfer", "data": recovery}
        return None, (
            "NOT SAVED: that wasn't a full phone number. Ask: \"I did not get a full phone "
            f'number. What full {_number_word(conv, noun)} would you like to use for this {noun}?" '
            "and wait for the answer. Don't read a stored number."
        )
    given_key = _phone_digits(str(phone_number).strip()) if given else None
    if (
        given
        and isinstance(pending, dict)
        and pending.get("given") == given_key
        and pending["frame"].get("location") == conv.variant_name
    ):
        # The answer to this number's readback: its reading is the one read back, so the
        # validator isn't asked again.
        proposed = pending["frame"].get("number")
        read_back = pending["frame"].get("source") == "provided"
    elif given:
        try:
            proposed, read_back = _given_number(conv, str(phone_number).strip())
        except Exception as e:
            conv.log.error(
                "Entity validation API unavailable", error_type=type(e).__name__
            )
            # The text can quote the caller's number: Studio only.
            conv.log.error(
                "Entity validation API unavailable: details", error=str(e), is_pii=True
            )
            return None, f"NOT SAVED: {VALIDATOR_UNAVAILABLE}"
        if proposed is None:
            recovery = record_phone_validation_error(
                conv, noun, digits, {"type": "error", "reason": "early_validation"}
            )
            if recovery is not None:
                return None, {"type": "transfer", "data": recovery}
            return None, f"NOT SAVED: {INVALID_NUMBER}"
    else:
        # "-" is the caller agreeing to the number they're calling from, if it can be used.
        offer_caller = use_caller and _caller_offerable(conv, caller, noun)
        proposed, read_back = (caller if offer_caller else None), False
        if use_caller and not offer_caller:
            # Asked again below for another number, without the caller ID checked twice.
            caller_checked = True
        if (
            not proposed
            and noun == "text"
            and known
            and caller_number_is_usable_for_booking(
                conv, known["number"], require_mobile=True
            )
        ):
            # A mobile already confirmed on this call is asked about before a new one.
            proposed = known["number"]
    if proposed:
        source = "provided"
        # The number already being read back stays a readback, whatever form it comes in.
        pending_frame = pending.get("frame") if isinstance(pending, dict) else None
        answers_readback = (
            isinstance(pending_frame, dict)
            and pending_frame.get("number") == proposed
            and pending_frame.get("location") == conv.variant_name
            and pending_frame.get("source") == "provided"
        )
        if not answers_readback and proposed == caller and not read_back:
            source = "caller_id"
        elif (
            not answers_readback
            and isinstance(conv.state.get("restaurant_lookup_contact"), dict)
            and conv.state.restaurant_lookup_contact.get("scope") == scope
            and proposed == conv.state.restaurant_lookup_contact.get("number")
        ):
            source = "lookup"
        frame = {
            "number": proposed,
            "source": source,
            "location": conv.variant_name,
            "noun": noun,
            "purpose": purpose,
            "scope": scope,
        }
        # A known number (caller ID or the selected booking's contact) needs no readback;
        # the final reservation question names it. A text always asks before sending.
        if source in {"caller_id", "lookup"} and noun != "text":
            conv.state.restaurant_phone_authorization = dict(frame)
            return proposed, None
        if _same_frame(pending, frame):
            if not confirmed(number_declined):
                if confirmed(number_confirmed):
                    return _authorize(conv, frame)
                return _ask(conv, frame, pending["line"], pending.get("given"))
            conv.state.restaurant_phone_proposal = None
            if noun == "text":
                return None, (
                    'NOT SENT: No text was sent. Say: "No problem, we can continue over the '
                    "phone.\" Then respect any refusal or conditions; don't collect another "
                    "texting number or repeat the offer without a new request."
                )
            return None, (
                "NOT CONFIRMED: the number isn't confirmed. Ask: \"What is the correct full "
                'contact number?" and wait for the answer. Never repeat a caller-ID or lookup '
                "number."
            )
        # A number the caller gave and confirmed earlier is named in the send question, not read
        # out again.
        collected = (
            known and known.get("source") == "provided" and known["number"] == proposed
        )
        text_to = (
            f"the number you gave for the {known['noun']}"
            if collected
            else _spoken(proposed)
        )
        line = (
            f"Shall I send this text to {text_to} now?"
            if noun == "text" and source == "provided"
            else f"Is the number for this {noun} {_spoken(proposed)}?"
            if source == "provided"
            else f"Shall I send this text to the {'number you are calling from' if source == 'caller_id' else 'contact number on the selected reservation'} now?"
        )
        return _ask(conv, frame, line, given_key)
    # Known existing contacts need no separate identity interview. Final exact
    # reservation confirmation authorizes the selected private contact frame.
    # A caller ID saved by a lookup still has to suit this contact (needs_mobile).
    if (
        known
        and noun != "text"
        and (
            known.get("source") != "caller_id"
            or _caller_offerable(conv, known["number"], noun)
        )
    ):
        conv.state.restaurant_phone_authorization = {
            **known,
            "noun": noun,
            "purpose": purpose,
        }
        return known["number"], None
    number_word = _number_word(conv, noun)
    offer_caller = (
        noun != "text" and not caller_checked and _caller_offerable(conv, caller, noun)
    )
    line = (
        f"Can I use the number you are calling from for this {noun}, or would you like to give a different {number_word}?"
        if offer_caller
        else f"What {number_word} would you like to use for this {noun}?"
    )
    conv.state.restaurant_phone_proposal = {
        "kind": "phone_request",
        "frame": {
            "number": None,
            "source": "requested",
            "location": conv.variant_name,
            "noun": noun,
            "purpose": purpose,
            "scope": scope,
        },
        "line": line,
    }
    then = (
        "If they agree to the number they are calling from, call this tool again with "
        'phone_number "-"; otherwise pass the number they give as digits.'
        if offer_caller
        else "Pass the number they give as digits."
    )
    if caller and noun != "text" and not offer_caller:
        then += (
            f" The number they're calling from can't be used for this {noun}: don't offer it "
            "or imply it could be used."
        )
    return None, (
        f'NO NUMBER YET: Ask: "{line}" and wait for the answer. {then} Never read out a stored '
        "caller-ID or lookup number."
    )


def record_collected_contact(conv, result):
    scope = _conversation_scope(conv)
    authorization = conv.state.get("restaurant_phone_authorization")
    if (
        scope is not None
        and isinstance(authorization, dict)
        and authorization.get("scope") == scope
        and result.get("e164") == authorization.get("number")
        and authorization.get("location") == conv.variant_name
    ):
        conv.state.restaurant_collected_contact = dict(authorization)
        # The saved contact answers any open number question, so the booking can
        # move on to review (a stale question would hold it in the contact step).
        conv.state.restaurant_phone_proposal = None
        reset_phone_validation(conv, authorization.get("noun"))
        if authorization.get("noun") in {"booking", "inquiry"}:
            previous = conv.state.get("guest_search_input_number")
            if previous != result["e164"]:
                clear_guest_identity(conv)
                if is_guest_search_enabled(conv):
                    run_guest_search(conv, phone_number=result["e164"])
        return True
    return False


def reset_phone_validation(conv, context):
    records = conv.state.get("restaurant_phone_validation_counts")
    if not isinstance(records, dict):
        records = {}
    conv.state.restaurant_phone_validation_counts = {
        **records,
        context: {"count": 0, "numbers": [], "calls": 0},
    }
    if context == "inquiry":
        conv.state.lp_phone_retry_count = 0


def record_phone_validation_error(conv, context, number, result):
    """Count an invalid number. Distinct numbers are attempts, so the same number passed again
    is one attempt; total calls are capped at twice the limit so a caller who keeps repeating
    a bad number still reaches the transfer."""
    if result.get("type") != "error" or result.get("reason") == "validator_unavailable":
        return None
    records = conv.state.get("restaurant_phone_validation_counts")
    if not isinstance(records, dict):
        records = {}
    entry = records.get(context)
    numbers = entry.get("numbers") if isinstance(entry, dict) else None
    if not isinstance(numbers, list):
        numbers = []
    calls = entry.get("calls") if isinstance(entry, dict) else None
    calls = (calls if isinstance(calls, int) else len(numbers)) + 1
    key = re.sub(r"\D", "", str(number or ""))
    if key not in numbers:
        numbers = [*numbers, key]
    entry = {"count": len(numbers), "numbers": numbers, "calls": calls}
    conv.state.restaurant_phone_validation_counts = {**records, context: entry}
    if context == "inquiry":
        conv.state.lp_phone_retry_count = entry["count"]
        if entry["count"] >= PHONE_RETRY_LIMIT or calls >= 2 * PHONE_RETRY_LIMIT:
            return _transfer_required(conv, "phone_number_collection_failed")
    return None
