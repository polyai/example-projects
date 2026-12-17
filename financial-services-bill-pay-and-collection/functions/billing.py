"""Bill pay rules, spoken formats, the ID&V gate and the call-state block.

The flows stay one prompt and a few tools each because the rules live here:
- what a phone payment may be: more than zero, no more than the balance due,
  no more than the phone payment cap, from a payment method on file, today or up to the
  payment horizon (`policy_*` attributes read through functions/policy.py; functions/payments.py
  applies them);
- how money, cards, dates and numbers are said ("$275.50", "Visa ending four
  two four two", "Friday the 6th", "four eight two one, one three zero nine");
- the balance sentence and its closing question;
- the CALL STATE block tool responses end with. On voice a step prompt is
  rendered once, when the step is entered, so state shown in the prompt would
  freeze; the latest tool response is always current.
"""

import re
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, idnv, policy
from functions.clock import local_now

# ID&V wording (design 2.1). The caller-ID question is passed to idnv, which only asks it when
# the caller ID is usable; the model can't see that, so the gate's return names the question.
CALLER_ID_QUESTION = "Is your account under the number you're calling from?"
PHONE_QUESTION = "What's the phone number on your account?"
GATE_OPENER = (
    "Sure, I can help with that. I'll just need to confirm a few details first."
)


@func_description("[UTIL] Bill pay rules and spoken formats, not callable directly")
def billing(conv: Conversation):
    return "Bill pay helpers module."


# --- Verification ------------------------------------------------------------


def gate(conv, resume: str):
    """Strict ID&V gate for an account task. None when the caller is verified; otherwise the
    caller is sent to verify_caller and this returns the opening line and the first question.
    A task switched off in real-time config (functions/connector_flows.py) transfers first."""
    off = connector_flows.switched_off(conv, resume)
    if off:
        return off
    if (
        idnv.require(
            conv, resume, strength=idnv.STRICT, caller_id_question=CALLER_ID_QUESTION
        )
        is None
    ):
        return None
    question = (
        CALLER_ID_QUESTION
        if idnv.state(conv)["pending"] == "caller_id"
        else PHONE_QUESTION
    )
    return (
        "NOT VERIFIED. If they already gave their phone number, date of birth or account number, "
        "call verify_caller with them now, before you reply. Otherwise say, in words like these: "
        f'"{GATE_OPENER} {question}" Then call verify_caller with their answer'
        f"{', a yes included' if question == CALLER_ID_QUESTION else ''}."
    )


def account(conv) -> dict | None:
    """The verified caller's account with its current balance, else None."""
    customer = idnv.customer(conv)
    if not customer or not idnv.is_verified(conv, idnv.STRICT):
        return None
    return api_client.get_account(conv, customer["id"])


def verified_account(conv) -> dict:
    """The verified caller's account. Only call after the strict gate has passed."""
    acct = account(conv)
    if acct is None:
        raise RuntimeError("verified_account called before strict ID&V")
    return acct


def first_name(conv) -> str:
    return (idnv.customer(conv) or {}).get("first_name", "")


# --- Money --------------------------------------------------------------------

ALL = "all"  # the model's value for the full balance
_AMOUNT = re.compile(r"\d+(?:\.\d{1,2})?")


def parse_amount(value) -> tuple[float | str | None, str]:
    """The amount the model passed: (number, '') for a decimal amount ('50', '275.50'; a '$'
    and thousands commas are only formatting), (ALL, '') for 'all', (None, '') when nothing was
    passed, and (None, problem) for anything else, such as number words."""
    text = str(value or "").strip()
    if not text:
        return None, ""
    if text.lower() == ALL:
        return ALL, ""
    number = text.replace("$", "").replace(",", "")
    if _AMOUNT.fullmatch(number):
        return round(float(number), 2), ""
    return None, (
        f"NOT AN AMOUNT: {text!r} isn't a number. Work out the amount they said and call "
        "update_payment again with it as a number like 50 or 275.50, or 'all' for the full "
        "balance. If you can't tell, ask them."
    )


def say_money(amount: float) -> str:
    """Natural amounts: '$150', '$275.50', '$2,500'. Cents only when there are some."""
    value = round(float(amount or 0), 2)
    if value == int(value):
        return f"${int(value):,}"
    return f"${value:,.2f}"


# --- Digits, cards and phone numbers -------------------------------------------

_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def _spell(chars: str) -> str:
    return " ".join(_WORDS[int(c)] if c.isdigit() else c.upper() for c in chars)


def say_digits(value: str) -> str:
    """Confirmation numbers in fours: '48211309' -> 'four eight two one, one three zero nine'."""
    chars = re.sub(r"[^A-Za-z0-9]", "", str(value or ""))
    return ", ".join(_spell(chars[i : i + 4]) for i in range(0, len(chars), 4))


_TOLL_FREE = {"800", "888", "877", "866", "855", "844", "833"}


def say_phone(value: str) -> str:
    """A phone number we say first, digit by digit in 3-3-4 groups; a toll-free prefix as
    'one eight hundred'. '1-800-555-0199' -> 'one eight hundred, five five five, zero one nine
    nine'."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        return _spell(digits)
    area, rest = digits[:3], f"{_spell(digits[3:6])}, {_spell(digits[6:])}"
    if area == "800":
        return f"one eight hundred, {rest}"
    if area in _TOLL_FREE:
        return f"one {_spell(area)}, {rest}"
    return f"{_spell(area)}, {rest}"


_METHOD = re.compile(r"^(?P<kind>.*?)\s+ending\s+(?P<last>\d{4})$", re.IGNORECASE)


def say_method(method: str) -> str:
    """'Visa ending 4242' -> 'Visa ending four two four two'."""
    m = _METHOD.match(str(method or "").strip())
    return f"{m['kind']} ending {_spell(m['last'])}" if m else str(method or "")


def short_method(method: str) -> str:
    """'Visa ending 4242' -> 'Visa'; 'checking account ending 6789' -> 'checking account'."""
    m = _METHOD.match(str(method or "").strip())
    return m["kind"] if m else str(method or "")


NEW_METHOD = "new"  # the model's value for a card or account that isn't on file


def match_method(value, methods: list[str]) -> str | None:
    """The method the model passed, by its ID: one of the methods on file exactly as listed
    ('Visa ending 4242'), case and surrounding spaces aside; NEW_METHOD for one that isn't on
    file; None for anything else."""
    text = " ".join(str(value or "").split()).lower()
    if text == NEW_METHOD:
        return NEW_METHOD
    return next((m for m in methods if " ".join(m.split()).lower() == text), None)


def method_ids(methods: list[str]) -> str:
    """The values update_payment takes for payment_method: "'Visa ending 4242', or 'new'"."""
    on_file = "".join(f"'{m}', " for m in methods)
    return f"{on_file}or '{NEW_METHOD}'" if methods else f"'{NEW_METHOD}'"


def method_problem(value, methods: list[str]) -> str:
    return (
        f"NOT A METHOD ID: {str(value).strip()!r} isn't one of the IDs. Call update_payment "
        f"again with one of: {method_ids(methods)} for a card or account not on file. If they "
        "haven't picked one, leave it blank; never pick for them."
    )


# --- Dates --------------------------------------------------------------------


def today(conv) -> date:
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (TypeError, ValueError):
        return local_now(conv).date()


def _ordinal(n: int) -> str:
    suffix = (
        "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"{n}{suffix}"


def say_day(conv, iso: str) -> str:
    """'today', 'tomorrow', 'Friday the 6th' within two weeks either way, then
    'Wednesday, December 2nd'. Never the year."""
    day = date.fromisoformat(iso)
    delta = (day - today(conv)).days
    if delta == 0:
        return "today"
    if delta == 1:
        return "tomorrow"
    if delta == -1:
        return "yesterday"
    if abs(delta) <= 14:
        return f"{day.strftime('%A')} the {_ordinal(day.day)}"
    return f"{day.strftime('%A')}, {day.strftime('%B')} {_ordinal(day.day)}"


def say_on(conv, iso: str) -> str:
    """'today', 'tomorrow', or 'on Friday the 6th'."""
    said = say_day(conv, iso)
    return said if said in ("today", "tomorrow", "yesterday") else f"on {said}"


def say_the(iso: str) -> str:
    """'the 16th', for a note that only needs the day of the month."""
    return f"the {_ordinal(date.fromisoformat(iso).day)}"


def date_in_words(day: date) -> str:
    """'Tuesday 3 November': a date read back to the model with its weekday."""
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B')}"


def parse_iso(value) -> date | None:
    """A YYYY-MM-DD date, or None if the value isn't one."""
    text = str(value or "").strip()
    if len(text) != 10:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def date_problem(conv, pay_date: str) -> tuple[str, str]:
    """(YYYY-MM-DD, '') for an allowed payment date, or ('', instruction) if not. The model
    works out the date and passes it as YYYY-MM-DD; code checks only that it is a real date,
    not in the past and within the payment horizon. It never picks another date."""
    first = today(conv)
    wanted = parse_iso(pay_date)
    if wanted is None:
        return "", (
            f"NOT A DATE: {str(pay_date).strip()!r} isn't a YYYY-MM-DD date. Work out the day "
            "they mean and call update_payment again with it as YYYY-MM-DD. If you can't tell, "
            'ask: "What day would you like it to go out?"'
        )
    if wanted < first:
        return "", (
            f"IN THE PAST: {date_in_words(wanted)} has gone. If that isn't the day they meant, "
            "check with them. Otherwise say: \"I can't backdate a payment, but I can make it "
            f'today. Would that work?" A yes → call update_payment with pay_date {first.isoformat()}.'
        )
    horizon = policy.payment_horizon_days(conv)
    latest = first + timedelta(days=horizon)
    if wanted > latest:
        return "", (
            f'TOO FAR AHEAD: {date_in_words(wanted)}. Say: "I can schedule a payment up to '
            f"{horizon} days ahead, so the latest would be {say_day(conv, latest.isoformat())}. "
            f'Would that work?" A yes → call update_payment with pay_date {latest.isoformat()}; '
            "another day → that day as YYYY-MM-DD."
        )
    return wanted.isoformat(), ""


# --- Balance ------------------------------------------------------------------


def balance_due_unscheduled(acct: dict) -> bool:
    return acct.get("balance", 0) > 0 and not (acct.get("scheduled_payments") or [])


def balance_sentence(conv, acct: dict, short: bool = False) -> str:
    """The balance and due date in one sentence, and a second only for scheduled payments.
    short: the payment flow's form ('Your balance is $150, due on Monday the 16th.')."""
    balance = round(float(acct.get("balance", 0)), 2)
    if balance < 0:
        return f"You're in credit by {say_money(-balance)}."
    if balance == 0:
        return "You don't owe anything at the moment."
    due = acct.get("due_date") or ""
    if due and date.fromisoformat(due) < today(conv):
        text = f"Your balance of {say_money(balance)} was due {say_on(conv, due)}."
    elif short:
        text = f"Your balance is {say_money(balance)}, due {say_on(conv, due)}."
    else:
        text = (
            f"Your balance is {say_money(balance)}, and it's due {say_on(conv, due)}."
        )
    scheduled = acct.get("scheduled_payments") or []
    if scheduled and not short:
        if len(scheduled) == 1:
            p = scheduled[0]
            when = "that day" if p["date"] == due else say_on(conv, p["date"])
            text += f" You've also got a {say_money(p['amount'])} payment set to go out {when}."
        else:
            items = ", and ".join(
                f"{say_money(p['amount'])} {say_on(conv, p['date'])}" for p in scheduled
            )
            text += f" You've also got payments set to go out: {items}."
    return text


def balance_instruction(conv, acct: dict, opener: str = "") -> str:
    """What the agent says for the balance: the sentence, then the closing question."""
    closing = (
        "Would you like to make a payment?"
        if balance_due_unscheduled(acct)
        else "Is there anything else I can help with?"
    )
    conv.state.balance_heard = True
    said = f"{opener} {balance_sentence(conv, acct)} {closing}".strip()
    return f'Say: "{said}"'


# --- Entry line ---------------------------------------------------------------


def take_entry_said(conv) -> bool:
    """True, once, when the tool that started a flow already gave its entry line: the flow's
    entry step then adds nothing. Cleared here, so a later entry says its line."""
    said = conv.state.entry_said is True
    conv.state.entry_said = False
    return said


# --- Call state -------------------------------------------------------------


def identity_line(conv) -> str:
    """idnv's state line in the bank's words, without a dangling "caller is" when the verified
    record has no first name (the demo account on mock data)."""
    line = idnv.state_line(conv).replace("member ID", "account number")
    return re.sub(r", caller is\s*$", "", line.replace("member id", "account number"))


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {identity_line(conv)}",
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)


def record_transaction(conv, summary: str, confirmation: str) -> None:
    """Keep the last payment for the confirmation text message and the goodbye."""
    conv.state.last_transaction_summary = summary
    conv.state.last_confirmation_number = confirmation
    conv.state.paid_this_call = True
