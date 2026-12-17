"""Billing API client: accounts, amounts due, payment methods on file and payments.

Every tool reads and writes through this module, so connecting a real billing
system means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches
  a real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every payment a call makes in conv.state, so two
test calls never see each other's changes. The seed data is rebuilt from the
functions below on every read and never mutated.

Fixtures (phone, date of birth, account number):
- John Smith, 201-555-0123, 1985-03-15, 1234567890: $150.00 due in 14 days,
  Visa ending 4242 on file, a $50.00 payment already scheduled for the due date
- Jane Doe, 212-555-0178, 1990-07-22, 0987654321: $275.50 due in 10 days,
  checking account ending 6789 on file
- Alex Rivera, 201-555-0144, 1978-11-02, 2468013579: $8,400.00 due in 20 days
  (for the phone payment limit), Mastercard ending 5454 and checking account
  ending 1357 on file
- Sam Lee, 201-555-0166, 1982-06-30, 1357924680: $150.00 that was due 5 days
  ago (overdue), Visa ending 8080 on file
- Robin Park, 201-555-0177, 1975-01-09, 1122334455: $90.00 due in 7 days, Visa
  ending 7777 on file; the mock payment API errors for this account, so the
  "payment can't be confirmed" path can be tested
- 201-555-0199: no account; 201-555-0150: flagged as a vulnerable customer

Lenient on mock data: verify_caller asks demo_account for a number that matches no record, so
any number verifies with whatever date of birth and account number the caller gives (a copy of
John Smith's account, balance and card on file, with no name). The listed numbers stay strict
test records for the fail paths, and so do the explicit no-account fixtures. Card and payment rules are the same for the demo.

The mock behaves like a billing API: a payment is refused (ValueError) when it
breaks a rule, and a card provider's decline would raise PaymentDeclined.
"""

import uuid
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import idnv
from functions.clock import local_now

LIVE_ENVS = ("pre-release", "pre_release", "live")

# Test numbers with no account, kept strict for the fail paths.
NO_ACCOUNT_NUMBERS = ("2015550199", "2015550122")
# Mock accounts whose payments fail at the API (no confirmation comes back).
PAYMENT_ERROR_ACCOUNTS = {"MOCK-A005"}


class PaymentDeclined(Exception):
    """The card provider or bank declined the payment. Nothing was taken."""


@func_description("[UTIL] Billing API client, not callable directly")
def api_client(conv: Conversation):
    return "Billing API client module."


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
    if conv is not None:
        try:
            return date.fromisoformat(conv.state.today_iso)
        except (TypeError, ValueError):  # today_iso unset or malformed
            pass
    return local_now(conv).date()


def _accounts(conv=None) -> list[dict]:
    today = _today(conv)

    def due(days: int) -> str:
        return (today + timedelta(days=days)).isoformat()

    return [
        {
            "id": "MOCK-A001",
            "first_name": "John",
            "last_name": "Smith",
            "phone": "2015550123",
            "dob": "1985-03-15",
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
            "first_name": "Jane",
            "last_name": "Doe",
            "phone": "2125550178",
            "dob": "1990-07-22",
            "member_id": "0987654321",
            "balance": 275.50,
            "due_date": due(10),
            "payment_methods": ["checking account ending 6789"],
            "scheduled_payments": [],
        },
        {
            "id": "MOCK-A003",
            "first_name": "Alex",
            "last_name": "Rivera",
            "phone": "2015550144",
            "dob": "1978-11-02",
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
            "first_name": "Sam",
            "last_name": "Lee",
            "phone": "2015550166",
            "dob": "1982-06-30",
            "member_id": "1357924680",
            "balance": 150.00,
            "due_date": due(-5),
            "payment_methods": ["Visa ending 8080"],
            "scheduled_payments": [],
        },
        {
            "id": "MOCK-A005",
            "first_name": "Robin",
            "last_name": "Park",
            "phone": "2015550177",
            "dob": "1975-01-09",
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

    Records carry dob (YYYY-MM-DD) and member_id (the account number), which is
    what functions/idnv.py's strict check compares.
    """
    if not use_mock_api(conv):
        _real_api_missing("find_accounts_by_phone")
    digits = _normalise_phone(phone)
    return [_public(a) for a in _accounts(conv) if a["phone"] == digits]


def strict_test_number(digits: str) -> bool:
    """A seeded number or an explicit no-account fixture: never a demo."""
    listed = [a["phone"] for a in _accounts()] + list(NO_ACCOUNT_NUMBERS)
    return digits in listed


def demo_account(conv, phone: str, dob: str, account_number: str) -> dict | None:
    """On mock data, the demo account for a number that matches no record: a copy of the first
    seeded account (its id, so its balance, due date and payment method come with it), with the
    caller's number, date of birth and account number, and no name (the check asks for none).
    None when the mock is off, the number is a strict test one, or a detail is missing."""
    digits = _normalise_phone(phone)
    if (
        not use_mock_api(conv)
        or not idnv.is_valid_phone(digits)
        or strict_test_number(digits)
    ):
        return None
    if not dob or not account_number:
        return None
    seed = _public(_accounts(conv)[0])
    return {
        **seed,
        "phone": digits,
        "dob": dob,
        "member_id": account_number,
        "first_name": "",
        "last_name": "",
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
