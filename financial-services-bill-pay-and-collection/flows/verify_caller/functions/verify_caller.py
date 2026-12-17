from _gen import *  # <AUTO GENERATED>
from functions import api_client, billing, idnv, payments
from functions.handoff import required_transfer as transfer

# Lines held in code (design 2.1 and section 3).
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
NOT_FULL_NUMBER = "Sorry, I didn't catch all of that. Could you give me the full number, including the area code?"
NO_ACCOUNT_NUMBER = (
    'If they don\'t have it to hand, say: "No problem. Would you like a moment to find it?" '
    "Where it's found comes only from your knowledge base. If they want a moment, call "
    "user_needs_time. Only if they don't want to look, call verify_caller with "
    "caller_cannot_verify='true'."
)


def _lookup(conv):
    """The accounts on a number. On mock data a number with no account gets the demo account,
    with the date of birth and account number the caller gave (idnv's state holds both by the
    time it looks the number up)."""

    def lookup(phone):
        found = api_client.find_accounts_by_phone(conv, phone)
        if found:
            return found
        s = idnv.state(conv)
        demo = api_client.demo_account(
            conv, phone, s.get("dob", ""), s.get("member_id", "")
        )
        return [demo] if demo else []

    return lookup


def _ask(question: str, extra: str = "") -> str:
    return f'Ask: "{question}" {extra}{idnv.CALL_AGAIN}'.replace("  ", " ")


def _next_step(conv, result) -> str:
    """The next question, in the design's words. idnv.py decides what is missing and counts
    every miss; it speaks of a 'member ID', which in a bank is the caller's account number."""
    say = result.say.replace("member ID", "account number")
    if result.outcome == "retry" and "NOT A FULL NUMBER" in say:
        head, _, _ = say.partition(": ")
        return f'{head}: that wasn\'t a full phone number. Say: "{NOT_FULL_NUMBER}" {idnv.CALL_AGAIN}'
    if result.outcome != "need" or not result.missing or not say.startswith("Ask for"):
        return say
    again = idnv.state(conv)["mismatches"] > 0
    first = result.missing[0]
    if first == "phone":
        return _ask(billing.PHONE_QUESTION)
    if first == "date_of_birth":
        return _ask(
            "Thanks. And your date of birth again?"
            if again
            else "Thanks. And what's your date of birth?"
        )
    return _ask(
        "And your account number again?"
        if again
        else "And what's your account number?",
        f"{NO_ACCOUNT_NUMBER} ",
    )


def _fresh_only(conv, date_of_birth: str, account_number: str) -> tuple[str, str]:
    """After a mismatch, a detail equal to the one that just failed is dropped unless the tool
    has asked for it again: RSN-1 re-sends the earlier date of birth or account number with the
    new phone answer. Once asked again, whatever the caller says counts, the same value included."""
    failed = conv.state.idnv_failed if isinstance(conv.state.idnv_failed, dict) else {}
    asked = conv.state.idnv_asked or ""
    dob = idnv.normalize_dob(date_of_birth)
    acct = idnv.normalize_id(account_number)
    if dob and dob == failed.get("dob") and asked != "date_of_birth":
        date_of_birth = ""
    if acct and acct == failed.get("member_id") and asked != "member_id":
        account_number = ""
    return date_of_birth, account_number


def _remember(conv, result, before: dict) -> None:
    """What the tool asks next, and the details a mismatch just failed on."""
    if result.outcome == "retry" and "don't match" in result.say:
        conv.state.idnv_failed = before
    conv.state.idnv_asked = (
        (result.missing or [""])[0] if result.outcome in ("need", "retry") else ""
    )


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
    if target:
        return f'Say "{opener}" Then carry on with their request in this same reply.'
    return f'Say: "{opener} How can I help?"'


@func_description(
    "Verify matching phone/DOB/account number after every answer; only this tool decides matches."
)
@func_parameter(
    "phone_number",
    "Phone THIS turn as digits/E.164, + first if a country code is given, even if incomplete; never add/guess/repeat.",
)
@func_parameter("date_of_birth", "DOB as YYYY-MM-DD.")
@func_parameter("account_number", "Account number as the digits supplied.")
@func_parameter(
    "caller_cannot_verify",
    "true=refuses after explanation, or lacks account number and declines finding it; otherwise false.",
)
@func_parameter(
    "phone_confirmed",
    "true=latest yes/acknowledgement to caller-ID question or same number after mismatch; pass no phone number. Otherwise false.",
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
    phone_number: str,
    date_of_birth: str,
    account_number: str,
    caller_cannot_verify: str,
    phone_confirmed: str,
):
    date_of_birth, account_number = _fresh_only(conv, date_of_birth, account_number)
    s = idnv.state(conv)
    before = {
        "dob": idnv.normalize_dob(date_of_birth) or s["dob"],
        "member_id": idnv.normalize_id(account_number) or s["member_id"],
    }
    try:
        result = idnv.verify_strict(
            conv,
            phone_number,
            date_of_birth,
            account_number,
            lookup=_lookup(conv),
            caller_cannot_verify=str(caller_cannot_verify).strip().lower() == "true",
            phone_confirmed=str(phone_confirmed).strip().lower() == "true",
            caller_id_question=billing.CALLER_ID_QUESTION,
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

    _remember(conv, result, before)
    return _next_step(conv, result)
