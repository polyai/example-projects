import re

from _gen import *  # <AUTO GENERATED>
from functions import api_client, cards, idnv
from functions.handoff import transfer

# The design's wording for each detail, asked one at a time with brief thanks.
ASK = {
    "phone": cards.PHONE_QUESTION,
    "date_of_birth": "Thanks. And your date of birth?",
    "member_id": "And lastly, your eight-digit member ID?",
}
ASK_AGAIN = {"member_id": "And your member ID?"}

# Member IDs in this template are digits only. Set to False if yours contain letters.
MEMBER_IDS_ARE_DIGITS = True


def _lookup(conv):
    """The members on a number. On mock data a number with no account gets the demo member, with
    the date of birth and member ID the caller gave (idnv's state holds both by the time it
    looks the number up)."""

    def lookup(phone):
        found = api_client.find_members_by_phone(conv, phone)
        if found:
            return found
        s = idnv.state(conv)
        demo = api_client.demo_member(
            conv, phone, s.get("dob", ""), s.get("member_id", "")
        )
        return [demo] if demo else []

    return lookup


def identity_line(conv) -> str:
    """idnv's state line, without a dangling "caller is" when the verified record has no first
    name (the demo member on mock data)."""
    return re.sub(r", caller is\s*$", "", idnv.state_line(conv))


def _member_id_problem(value) -> str:
    """Member IDs in this template are digits. A non-empty ID that isn't digits once spaces and
    dashes are stripped is refused, so the model asks again rather than idnv checking it. Set
    MEMBER_IDS_ARE_DIGITS to False if your member IDs contain letters (idnv then takes letters
    and digits)."""
    text = str(value or "").replace(" ", "").replace("-", "")
    if not text or not MEMBER_IDS_ARE_DIGITS or (text.isascii() and text.isdigit()):
        return ""
    return (
        "NOT CHECKED: pass member_id as the digits the caller said, like 58204417, never as "
        "words. If you didn't catch it, ask for it again."
    )


def _wording(conv, result) -> str:
    """The design's question for what's missing next, added to idnv's return."""
    if result.outcome != "need" or not result.missing:
        return ""
    first = result.missing[0]
    if first == "phone":
        return ""  # idnv's return already names the caller-ID question or the phone question
    after_miss = idnv.state(conv)["mismatches"] > 0
    question = (ASK_AGAIN if after_miss else {}).get(first, ASK[first])
    return f' Ask it as: "{question}"'


@func_description(
    "Check who the caller is from the phone number on their account, their date of birth and their member ID. Call it whenever the caller gives any of these, or answers a question this tool asked."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as digits (2015550123), or as E.164 with + and the country code if they gave one. Never add, guess or repeat digits. Empty string if they gave no number.",
)
@func_parameter(
    "date_of_birth", "Their date of birth as YYYY-MM-DD. Empty if not given."
)
@func_parameter(
    "member_id",
    "Their member ID as digits, e.g. '58204417'. Empty string if not given.",
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try. Otherwise 'false'.",
)
@func_parameter(
    "phone_confirmed",
    "'true' when the caller's latest reply agrees to the phone question this tool asked: that the number they're calling from is the one on their account, or that it's the same number after a miss. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question agrees. Otherwise 'false'.",
)
@func_parameter(
    "member_id_confirmed",
    "'true' when the caller's latest reply agrees to the member ID this tool read back. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that readback agrees; a different ID is a correction, passed as member_id. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just check those details.", 3), ("Just a moment.", 3)],
)
def verify_caller(
    conv: Conversation,
    flow: Flow,
    phone_number: str,
    date_of_birth: str,
    member_id: str,
    caller_cannot_verify: str,
    phone_confirmed: str,
    member_id_confirmed: str,
):
    # After a failed check every detail is asked for again, so a date of birth or member ID
    # passed before it has been asked for since the miss is an old value: it's dropped, never
    # re-checked or read back.
    reask = list(conv.state.idnv_reask or [])
    if "date_of_birth" in reask:
        date_of_birth = ""
    if "member_id" in reask:
        member_id = ""
    id_problem = _member_id_problem(member_id)
    if id_problem:
        member_id = ""  # the other details given with it are still taken
    try:
        result = idnv.verify_strict(
            conv,
            phone_number,
            date_of_birth,
            member_id,
            lookup=_lookup(conv),
            caller_cannot_verify=cards.confirmed(caller_cannot_verify),
            phone_confirmed=cards.confirmed(phone_confirmed),
            caller_id_question=cards.CALLER_ID_QUESTION,
            read_back_member_id=True,
            member_id_confirmed=cards.confirmed(member_id_confirmed),
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return transfer(conv, "API_ERROR")

    if result.outcome == "retry" and set(result.missing) >= {
        "date_of_birth",
        "member_id",
    }:
        reask = ["date_of_birth", "member_id"]  # a failed check: ask for both again
    elif result.outcome == "need" and result.missing and result.missing[0] in reask:
        reask.remove(result.missing[0])  # asked for now: the next answer counts
    conv.state.idnv_reask = reask

    if result.failed:
        # transfer speaks one line for every ID&V failure reason, so the caller never learns
        # which detail was wrong or whether an account exists on the number.
        return transfer(conv, result.handoff_reason or "IDNV_FAILED")

    if id_problem and result.outcome == "need":
        # Nothing else was wrong: say what was wrong with the member ID. Any other problem (a
        # phone number to ask again) comes first, and the member ID is asked for after it.
        return f"{identity_line(conv)}\n{id_problem}"

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        thanks = (
            f'VERIFIED. Say "Thanks, {first}." '
            if first
            else 'VERIFIED. Say "Thanks." '
        )
        if target == "check_cards":
            conv.exit_flow()
            picked = cards.select_card_for_task(conv, "check")
            card = cards.selected_card(conv)
            return thanks + (
                cards.card_status_instruction(conv, card) if card else picked
            )
        if target:
            conv.goto_flow(target)
            return (
                thanks
                + "Then carry on with their request in this same reply, following the "
                "next instruction, without asking for anything they've already said."
            )
        conv.exit_flow()
        return thanks + 'Then ask: "How can I help?"'

    # idnv's return is passed through whole. On a miss it names the attempt ("attempt 1 of 2"),
    # says what to ask again, and ends by telling the model to call verify_caller again with
    # whatever the caller says. The member ID readback before the final check is idnv's too.
    return f"{identity_line(conv)}\n{result.say}{_wording(conv, result)}"
