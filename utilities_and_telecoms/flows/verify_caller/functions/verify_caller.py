"""Strict ID&V for a utility account: the account number (or the phone number on the account),
the account holder's full name and the ZIP code (or postcode) of the supply address, all on one
record.

functions/idnv.py is the shared module, copied unchanged: its state, phone-number handling
(caller-ID question, unclear numbers), name matching and normalisers are
used as they are. The check itself is here, because a utility identifies an account by its
number or phone plus name and ZIP code rather than idnv's phone + date of birth + member ID. A
pass is recorded in idnv's state as STRICT, so idnv.require(..., STRICT) and the account tools
treat it exactly like idnv.verify_strict's.

Lenient on mock data: an account or phone number with no record verifies under the name and
ZIP code the caller gives (api_client.demo_account). The fixtures stay strict.
"""

import re

from _gen import *  # <AUTO GENERATED>
from functions import api_client, billing, idnv, moves, payments
from functions.handoff import required_transfer as transfer

MAX_MISMATCHES = 2

# Lines held in code.
FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to confirm your details, so I'll put you through to a colleague "
    "who can help. One moment, please."
)
DECLINED_UTTERANCE = (
    "That's okay. A colleague can help you another way. I'll put you through now. One moment, "
    "please."
)
API_ERROR_UTTERANCE = (
    "I'm sorry, I can't look up accounts right now, so I'll put you through to a colleague who "
    "can help. One moment, please."
)
NOT_FULL_NUMBER = (
    "Sorry, I didn't catch all of that. Could you give me the full number, starting with the "
    "area code?"
)
MISMATCH_LINE = (
    "I'm sorry, those details don't match what we have. Could we try once more? What's your "
    "account number, or the phone number on the account?"
)
NAME_QUESTION = "Thanks. And what's the full name on the account?"
NAME_AGAIN = "Thanks. And the full name on the account again?"
NO_ACCOUNT_NUMBER = (
    "If they don't have the account number, the phone number on the account is fine: ask for "
    "that instead. Only if they have neither and don't want to look, call verify_caller with "
    "caller_cannot_verify='true'."
)


def postcode_question(conv, again: bool = False) -> str:
    label = billing.postcode_label(conv)
    return (
        f"And the {label} again?"
        if again
        else f"And what's the {label} at the address we supply?"
    )


def normalize_postcode(value) -> str:
    """Letters and digits, upper case: '07030', 'SW1A1AA'. A US ZIP+4 keeps its first five."""
    text = re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()
    if text.isdigit() and len(text) in (5, 9):
        return text[:5]
    return text


def same_postcode(said: str, on_file: str) -> bool:
    return bool(said) and normalize_postcode(said) == normalize_postcode(on_file)


def _say(question: str, extra: str = "") -> str:
    return f'Ask: "{question}" {extra}{idnv.CALL_AGAIN}'.replace("  ", " ")


def _lookup(conv, s) -> tuple[list[dict], str]:
    """The records for the identifier the caller gave, and how they were found. On mock data an
    identifier with no record gets the demo account under the caller's name and ZIP code."""
    if s["member_id"]:
        found, method = (
            api_client.find_accounts_by_number(conv, s["member_id"]),
            "account",
        )
    else:
        found, method = api_client.find_accounts_by_phone(conv, s["phone"]), "phone"
    if found:
        return found, method
    demo = api_client.demo_account(
        conv,
        "" if s["member_id"] else s["phone"],
        s["member_id"],
        s["name"],
        s.get("postcode", ""),
    )
    return ([demo] if demo else []), method


def _mismatch(conv, s) -> idnv.Result:
    """No account, or a detail that doesn't match: the same reply either way, never saying
    which detail failed. Everything is cleared and asked again. Counted by distinct details,
    as idnv counts, with idnv's cap on repeats."""
    again = not idnv._first_try(
        s,
        "utility",
        s["phone"],
        s["member_id"],
        s["name"].casefold(),
        s.get("postcode", ""),
    )
    if not again:
        s["mismatches"] += 1
    capped = idnv._capped(s, "mismatch", MAX_MISMATCHES)
    used_phone = s["phone"]
    s.update(
        previous_phone=used_phone,
        phone="",
        member_id="",
        name="",
        postcode="",
        pending="previous" if used_phone else "",
    )
    conv.state.idnv = s
    if s["mismatches"] >= MAX_MISMATCHES or capped:
        s["status"] = "failed"
        conv.state.idnv = s
        conv.write_metric("IDNV_FAILED", idnv.FAILED_REASON_MISMATCH)
        return idnv.Result("failed", handoff_reason=idnv.FAILED_REASON_MISMATCH)
    s["question"] = MISMATCH_LINE
    conv.state.idnv = s
    same = (
        " If they say it's the same phone number as before, pass phone_confirmed='true' and no "
        "phone number."
        if used_phone
        else ""
    )
    return idnv.Result(
        "retry",
        missing=["identifier", "name", "postcode"],
        say=(
            f"NOT VERIFIED (attempt {s['mismatches']} of {MAX_MISMATCHES}): those details don't "
            "match our records; never say which one, or whether there's an account. Say: "
            f'"{MISMATCH_LINE}" Then ask again for the full name and the {billing.postcode_label(conv)}, '
            f"one at a time. Never read anything back.{same} Pass only what they say from now "
            f"on, never the details they gave before.{idnv.REPEAT_LINE if again else ''} "
            f"{idnv.CALL_AGAIN}"
        ),
    )


def check(
    conv,
    phone,
    account_number,
    name,
    postcode,
    caller_cannot_verify: bool = False,
    phone_confirmed: bool = False,
) -> idnv.Result:
    """The utility check. Call with whatever the caller has given so far."""
    s = idnv.state(conv)
    s.setdefault("postcode", "")
    if idnv.is_verified(conv, idnv.STRICT):
        return idnv.Result("verified", customer=s["customer"])
    if s["status"] == "failed":
        return idnv.Result("failed", handoff_reason=idnv.FAILED_REASON_MISMATCH)
    if caller_cannot_verify:
        s["status"] = "failed"
        conv.state.idnv = s
        conv.write_metric("IDNV_FAILED", idnv.FAILED_REASON_DECLINED)
        return idnv.Result("failed", handoff_reason=idnv.FAILED_REASON_DECLINED)

    acct = idnv.normalize_id(account_number)
    if acct:
        s["member_id"] = acct
    if str(name or "").strip():
        s["name"] = str(name).strip()
    if str(postcode or "").strip():
        s["postcode"] = normalize_postcode(postcode)
    conv.state.idnv = s

    if not s["member_id"]:
        retry = idnv._take_phone(conv, s, phone, idnv.MAX_UNCLEAR, phone_confirmed)
        if retry:
            return retry

    again = s["mismatches"] > 0
    if not s["member_id"] and not s["phone"]:
        if idnv._offers_caller_id(conv, s, idnv.STRICT):
            return idnv.Result(
                "need",
                missing=["identifier"],
                say=idnv._ask_caller_id(conv, s, billing.CALLER_ID_QUESTION),
            )
        return idnv.Result(
            "need",
            missing=["identifier"],
            say=_say(billing.ACCOUNT_QUESTION, f"{NO_ACCOUNT_NUMBER} "),
        )
    if not s["name"]:
        return idnv.Result(
            "need", missing=["name"], say=_say(NAME_AGAIN if again else NAME_QUESTION)
        )
    if not s["postcode"]:
        return idnv.Result(
            "need", missing=["postcode"], say=_say(postcode_question(conv, again))
        )

    records, method = _lookup(conv, s)
    record = next(
        (
            r
            for r in records
            if idnv.name_matches(s["name"], r.get("first_name"), r.get("last_name"))
            and same_postcode(s["postcode"], r.get("postcode", ""))
        ),
        None,
    )
    if record is None:
        return _mismatch(conv, s)
    if not s["phone"]:
        s["phone"] = record.get("phone", "")
    s.update(status="verified", strength=idnv.STRICT, method=f"{method}_name_postcode")
    s["customer"] = record
    conv.state.idnv = s
    conv.write_metric("IDNV_SUCCESS", s["method"])
    return idnv.Result("verified", customer=record)


def _next_step(conv, result) -> str:
    say = result.say
    if result.outcome == "retry" and "NOT A FULL NUMBER" in say:
        head, _, _ = say.partition(": ")
        return f'{head}: that wasn\'t a full phone number. Say: "{NOT_FULL_NUMBER}" {idnv.CALL_AGAIN}'
    return say


def _verified_line(conv, first: str, target: str) -> str:
    """What the caller hears on success: the thanks, then the task, in the same reply."""
    opener = (
        f"Thanks, {first}, that's all confirmed."
        if first
        else "Thanks, that's all confirmed."
    )
    if target == "account_balance":
        acct = billing.verified_account(conv)
        conv.write_metric("BALANCE_GIVEN")
        return billing.balance_instruction(conv, acct, opener)
    if target == "make_payment":
        return payments.entry_instruction(conv, opener)
    if target == "moving_home":
        return moves.entry_instruction(conv, opener)
    if target:
        return f'Say "{opener}" Then carry on with their request in this same reply.'
    return f'Say: "{opener} How can I help?"'


@func_description(
    "Verify the account after every answer; only this tool decides matches."
)
@func_parameter(
    "account_number",
    "Account number given this turn, in digits and letters (never number words), or empty.",
)
@func_parameter(
    "phone_number",
    "Phone number on the account as said THIS turn, including incomplete digits; never add, guess or repeat. Empty if they gave an account number. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter("full_name", "Account holder's full name as said, or empty.")
@func_parameter(
    "postcode",
    "ZIP code or postcode of the supply address, in digits and letters (07030, SW1A 1AA), or empty.",
)
@func_parameter(
    "caller_cannot_verify",
    "true=refuses after explanation, or has neither account number nor phone on the account; otherwise false.",
)
@func_parameter(
    "phone_confirmed",
    "true=latest yes/acknowledgement to the caller-ID question or same number after a mismatch; pass no phone number. Otherwise false.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("Just a moment while I check those details.", 3),
        ("Nearly there.", 3),
    ],
)
def verify_caller(
    conv: Conversation,
    flow: Flow,
    account_number: str,
    phone_number: str,
    full_name: str,
    postcode: str,
    caller_cannot_verify: str,
    phone_confirmed: str,
):
    try:
        result = check(
            conv,
            phone_number,
            account_number,
            full_name,
            postcode,
            caller_cannot_verify=str(caller_cannot_verify).strip().lower() == "true",
            phone_confirmed=str(phone_confirmed).strip().lower() == "true",
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return transfer(conv, "API_ERROR", API_ERROR_UTTERANCE)

    if result.failed:
        line = (
            DECLINED_UTTERANCE
            if result.handoff_reason == idnv.FAILED_REASON_DECLINED
            else FAIL_UTTERANCE
        )
        return transfer(conv, result.handoff_reason, line)

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        line = _verified_line(conv, first, target)
        if target:
            conv.state.entry_said = True  # the flow's entry step says nothing more
            conv.goto_flow(target)
        else:
            conv.exit_flow()
        return line

    return _next_step(conv, result)
