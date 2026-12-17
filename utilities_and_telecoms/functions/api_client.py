"""Billing and CRM client: accounts, amounts due, payment methods on file, payments, known
outages, fault reports, home moves, messages and priority-services flags.

Every tool reads and writes through this module, so connecting a real billing or CRM
system means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches
  a real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every payment a call makes in conv.state, so two
test calls never see each other's changes. The seed data is rebuilt from the
functions below on every read and never mutated.

Fixtures (account number, phone, name, ZIP code):
- 1234567890, 201-555-0123, John Smith, 07030: $150.00 due in 14 days, Visa ending 4242 on
  file, a $50.00 payment already scheduled for the due date
- 0987654321, 212-555-0178, Jane Doe, 10001: $275.50 due in 10 days, checking account ending
  6789 on file
- 2468013579, 201-555-0144, Alex Rivera, 07302: $8,400.00 due in 20 days (for the phone
  payment limit), Mastercard ending 5454 and checking account ending 1357 on file
- 1357924680, 201-555-0166, Sam Lee, 07030: $150.00 that was due 5 days ago (overdue), Visa
  ending 8080 on file
- 1122334455, 201-555-0177, Robin Park, 07102: $90.00 due in 7 days, Visa ending 7777 on file;
  the mock payment API errors for this account, so the "payment can't be confirmed" path can
  be tested
- 201-555-0199 and account 9999999999: no account; 201-555-0150: flagged as a vulnerable
  customer

Known outages (OUTAGES): ZIP 07302 (power, back by 6pm today) and ZIP 10001 (broadband, back
by tomorrow morning). Any other ZIP or postcode has no known outage, so a fault report is taken.

Lenient on mock data: verify_caller asks demo_account for an account number or phone number
that matches no record, so any caller verifies under the name and ZIP code they give (a copy of
John Smith's account, balance and card on file, with their name). The listed numbers stay strict
test records for the fail paths, and so do the explicit no-account fixtures. Card and payment
rules are the same for the demo.

The mock behaves like a billing API: a payment is refused (ValueError) when it
breaks a rule, and a card provider's decline would raise PaymentDeclined.
"""

import re
import uuid
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import idnv
from functions.clock import local_now

LIVE_ENVS = ("pre-release", "pre_release", "live")

# Test numbers with no account, kept strict for the fail paths.
NO_ACCOUNT_NUMBERS = ("2015550199", "2015550122")
NO_ACCOUNT_IDS = ("9999999999",)

# Known outages by area: a US ZIP code (5 digits) or a UK postcode's outward code ("SW1A").
OUTAGES = {
    "07302": {
        "service": "power",
        "restore": "by 6pm today",
        "cause": "a damaged cable",
    },
    "10001": {
        "service": "broadband",
        "restore": "by tomorrow morning",
        "cause": "planned work",
    },
}
# Mock accounts whose payments fail at the API (no confirmation comes back).
PAYMENT_ERROR_ACCOUNTS = {"MOCK-A005"}


class PaymentDeclined(Exception):
    """The card provider or bank declined the payment. Nothing was taken."""


@func_description("[UTIL] Billing API client, not callable directly")
def api_client(conv: Conversation):
    return "Billing and CRM client module."


# --- Mock or real ---------------------------------------------------------


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your billing API here, or keep USE_MOCK_API on"
    )


# --- Seed data --------------------------------------------------------------


def _today(conv=None) -> date:
    try:
        return date.fromisoformat(
            getattr(getattr(conv, "state", None), "today_iso", None)
        )
    except (AttributeError, TypeError, ValueError):
        return local_now(conv).date()


def _accounts(conv=None) -> list[dict]:
    today = _today(conv)

    def due(days: int) -> str:
        return (today + timedelta(days=days)).isoformat()

    return [
        {
            "id": "MOCK-A001",
            "postcode": "07030",
            "first_name": "John",
            "last_name": "Smith",
            "phone": "2015550123",
            "member_id": "1234567890",
            "balance": 150.00,
            "due_date": due(14),
            "payment_methods": ["Visa ending 4242"],
            "scheduled_payments": [
                {"amount": 50.00, "method": "Visa ending 4242", "date": due(14)}
            ],
        },
        {
            "id": "MOCK-A002",
            "postcode": "10001",
            "first_name": "Jane",
            "last_name": "Doe",
            "phone": "2125550178",
            "member_id": "0987654321",
            "balance": 275.50,
            "due_date": due(10),
            "payment_methods": ["checking account ending 6789"],
            "scheduled_payments": [],
        },
        {
            "id": "MOCK-A003",
            "postcode": "07302",
            "first_name": "Alex",
            "last_name": "Rivera",
            "phone": "2015550144",
            "member_id": "2468013579",
            "balance": 8400.00,
            "due_date": due(20),
            "payment_methods": [
                "Mastercard ending 5454",
                "checking account ending 1357",
            ],
            "scheduled_payments": [],
        },
        {
            "id": "MOCK-A004",
            "postcode": "07030",
            "first_name": "Sam",
            "last_name": "Lee",
            "phone": "2015550166",
            "member_id": "1357924680",
            "balance": 150.00,
            "due_date": due(-5),
            "payment_methods": ["Visa ending 8080"],
            "scheduled_payments": [],
        },
        {
            "id": "MOCK-A005",
            "postcode": "07102",
            "first_name": "Robin",
            "last_name": "Park",
            "phone": "2015550177",
            "member_id": "1122334455",
            "balance": 90.00,
            "due_date": due(7),
            "payment_methods": ["Visa ending 7777"],
            "scheduled_payments": [],
        },
    ]


def _ledger(conv) -> dict:
    """This call's payments, kept in conv.state."""
    ledger = conv.state.mock_ledger
    if not isinstance(ledger, dict):
        ledger = {"transactions": []}
        conv.state.mock_ledger = ledger
    return ledger


def _normalise_phone(value) -> str:
    return idnv.normalize_phone(value)


def _public(account: dict) -> dict:
    """A copy of an account record; the seed data is never mutated."""
    return {
        **account,
        "payment_methods": list(account["payment_methods"]),
        "scheduled_payments": [dict(p) for p in account["scheduled_payments"]],
    }


# --- Accounts ---------------------------------------------------------------


def find_accounts_by_phone(conv, phone: str) -> list[dict]:
    """Every account on this phone number (an empty list when there is none).

    Records carry first_name, last_name, postcode and member_id (the account number), which is
    what verify_caller compares."""
    if not use_mock_api(conv):
        _real_api_missing("find_accounts_by_phone")
    digits = _normalise_phone(phone)
    return [_public(a) for a in _accounts(conv) if a["phone"] == digits]


def find_accounts_by_number(conv, account_number: str) -> list[dict]:
    """The account with this account number, as a list (empty when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_accounts_by_number")
    wanted = idnv.normalize_id(account_number)
    return [
        _public(a)
        for a in _accounts(conv)
        if idnv.normalize_id(a["member_id"]) == wanted
    ]


def strict_test_number(digits: str) -> bool:
    """A seeded phone number or an explicit no-account fixture: never a demo."""
    listed = [a["phone"] for a in _accounts()] + list(NO_ACCOUNT_NUMBERS)
    return digits in listed


def strict_test_account(account_number: str) -> bool:
    """A seeded account number or an explicit no-account fixture: never a demo."""
    wanted = idnv.normalize_id(account_number)
    listed = [a["member_id"] for a in _accounts()] + list(NO_ACCOUNT_IDS)
    return wanted in listed


def demo_account(
    conv, phone: str, account_number: str, name: str, postcode: str
) -> dict | None:
    """On mock data, the demo account for an account number or phone number that matches no
    record: a copy of the first seeded account (its id, so its balance, due date and payment
    method come with it), under the name and ZIP code the caller gave. None when the mock is
    off, the number is a strict test one, or the name or ZIP code is missing."""
    if not use_mock_api(conv):
        return None
    digits = _normalise_phone(phone)
    if account_number:
        if strict_test_account(account_number):
            return None
    elif not idnv.is_valid_phone(digits) or strict_test_number(digits):
        return None
    parts = str(name or "").split()
    if not parts or not str(postcode or "").strip():
        return None
    seed = _public(_accounts(conv)[0])
    return {
        **seed,
        "phone": digits or seed["phone"],
        "member_id": idnv.normalize_id(account_number) or seed["member_id"],
        "first_name": parts[0].capitalize(),
        "last_name": " ".join(parts[1:]),
        "postcode": str(postcode).strip(),
        "demo": True,
    }


def get_account(conv, account_id: str) -> dict | None:
    """The account with its current balance due (less this call's payments made today)
    and its scheduled payments (including any this call scheduled)."""
    if not use_mock_api(conv):
        _real_api_missing("get_account")
    account = next((a for a in _accounts(conv) if a["id"] == account_id), None)
    if account is None:
        return None
    account = _public(account)
    today = _today(conv).isoformat()
    for t in _ledger(conv)["transactions"]:
        if t["account_id"] != account_id:
            continue
        if t["date"] <= today:
            account["balance"] = round(account["balance"] - t["amount"], 2)
        else:
            account["scheduled_payments"].append(
                {"amount": t["amount"], "method": t["method"], "date": t["date"]}
            )
    return account


# --- Payments ----------------------------------------------------------------


def _confirmation_number() -> str:
    return str(uuid.uuid4().int)[:8]


def make_payment(
    conv, account_id: str, amount: float, method: str, pay_date: str
) -> dict:
    """Pay toward the balance with a payment method on file, today or on a future date.
    Returns the transaction with new_balance (the balance due once it posts)."""
    if not use_mock_api(conv):
        _real_api_missing("make_payment")
    account = get_account(conv, account_id)
    if account is None:
        raise ValueError("unknown account")
    if method not in account["payment_methods"]:
        raise ValueError("payment method not on file")
    if amount <= 0 or amount > account["balance"]:
        raise ValueError("amount not allowed")
    if account_id in PAYMENT_ERROR_ACCOUNTS:
        raise TimeoutError("mock billing API did not confirm the payment")
    transaction = {
        "id": f"MOCK-T{uuid.uuid4().hex[:6].upper()}",
        "account_id": account_id,
        "amount": round(amount, 2),
        "method": method,
        "date": pay_date,
        "confirmation_number": _confirmation_number(),
    }
    ledger = _ledger(conv)
    ledger["transactions"] = ledger["transactions"] + [transaction]
    conv.state.mock_ledger = ledger
    return {**transaction, "new_balance": round(account["balance"] - amount, 2)}


# --- Outages, faults, moves, messages and priority flags -----------------------------------


def _reference(prefix: str) -> str:
    return f"{prefix}{str(uuid.uuid4().int)[:6]}"


def _keep(conv, kind: str, record: dict) -> dict:
    ledger = _ledger(conv)
    ledger[kind] = list(ledger.get(kind) or []) + [record]
    conv.state.mock_ledger = ledger
    return record


def area_key(postcode: str) -> str:
    """The area an outage list is keyed by: a US ZIP's five digits, or a UK postcode's outward
    code ('SW1A 1AA' -> 'SW1A'). '' when it's neither."""
    text = re.sub(r"\s+", " ", str(postcode or "").strip().upper())
    digits = re.sub(r"\D", "", text)
    if re.fullmatch(r"\d{5}(-?\d{4})?", text.replace(" ", "")):
        return digits[:5]
    m = re.fullmatch(r"([A-Z]{1,2}\d[A-Z\d]?) ?(\d[A-Z]{2})?", text)
    return m.group(1) if m else ""


def known_outage(conv, postcode: str, service: str = "") -> dict | None:
    """A known outage in this area (for this service, when one is named), else None."""
    if not use_mock_api(conv):
        _real_api_missing("known_outage")
    outage = OUTAGES.get(area_key(postcode))
    if not outage:
        return None
    wanted = str(service or "").strip().lower()
    if wanted and wanted not in ("", "any", "unknown") and wanted != outage["service"]:
        return None
    return dict(outage)


def report_fault(conv, details: dict) -> dict:
    """Log a fault report and return it with its reference."""
    if not use_mock_api(conv):
        _real_api_missing("report_fault")
    return _keep(conv, "faults", {**details, "reference": _reference("F")})


def request_move(conv, account_id: str, details: dict) -> dict:
    """Log a home move on the account and return it with its reference."""
    if not use_mock_api(conv):
        _real_api_missing("request_move")
    return _keep(
        conv,
        "moves",
        {**details, "account_id": account_id, "reference": _reference("M")},
    )


def leave_message(conv, details: dict) -> dict:
    """Pass a message to the team and return it with its reference."""
    if not use_mock_api(conv):
        _real_api_missing("leave_message")
    return _keep(conv, "messages", {**details, "reference": _reference("C")})


def flag_priority(conv, account_id: str, reason: str) -> dict:
    """Flag the caller for priority services (medical equipment that needs power)."""
    if not use_mock_api(conv):
        _real_api_missing("flag_priority")
    return _keep(conv, "priority_flags", {"account_id": account_id, "reason": reason})
