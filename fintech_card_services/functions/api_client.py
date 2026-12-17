"""Card platform API client: members, cards, transactions, disputes and limits.

Every tool reads and writes through this module, so connecting a real card
platform means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches
  a real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every change a call makes (activations, blocks, new limits,
disputes) in conv.state, so two test calls never see each other's changes.
The seed data is rebuilt from the functions below on every read and never
mutated.

Fixtures:
- Alex Rivera, 201-555-0123, DOB 1988-11-03, member ID 58204417:
  debit 7821 (active, $2,500 daily / $1,000 per purchase),
  credit 3345 (not activated); $347.82 "Unknown Merchant - Lagos" on the debit card
- Morgan Chen, 212-555-0178, DOB 1995-04-18, member ID 58204452: debit 9012 (active),
  credit 5567 (frozen); a pending $999 at Apple.com on the debit card
- Taylor Brooks, 201-555-0150, DOB 1992-08-27, member ID 58204489: credit 6678 (active),
  $799.99 "Suspicious Online Store"
- 201-555-0199: no account

Lenient on mock data: verify_caller asks demo_member for a number that matches no record, so any
number verifies with whatever date of birth and member ID the caller gives (a copy of Alex
Rivera's membership, cards and transactions, with no name). The listed numbers stay strict test
records for the fail paths, and so do the explicit no-account fixtures. Card-security rules are the same for the demo.
"""

from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import idnv
from functions.clock import local_now

LIVE_ENVS = ("pre-release", "pre_release", "live")

# The limit ranges update_limits enforces are the business's policy_*_spend_range attributes
# (functions/policy.py).
PROVISIONAL_CREDIT_MINIMUM = 50.00
# Test numbers with no account, kept strict for the fail paths.
NO_ACCOUNT_NUMBERS = ("2015550199", "2015550124")


@func_description("[UTIL] Card platform API client, not callable directly")
def api_client(conv: Conversation):
    return "Card platform API client module."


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
        f"{name}: connect your card platform API here, or keep USE_MOCK_API on"
    )


# --- Seed data --------------------------------------------------------------


def _today(conv) -> date:
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (AttributeError, TypeError, ValueError):
        return local_now(conv).date()


def _members() -> list[dict]:
    return [
        {
            "id": "C001",
            "first_name": "Alex",
            "last_name": "Rivera",
            "phone": "2015550123",
            "dob": "1988-11-03",
            "member_id": "58204417",
        },
        {
            "id": "C002",
            "first_name": "Morgan",
            "last_name": "Chen",
            "phone": "2125550178",
            "dob": "1995-04-18",
            "member_id": "58204452",
        },
        {
            "id": "C003",
            "first_name": "Taylor",
            "last_name": "Brooks",
            "phone": "2015550150",
            "dob": "1992-08-27",
            "member_id": "58204489",
        },
    ]


def _seed_cards() -> list[dict]:
    def card(card_id, member, kind, last_four, status, daily, per_purchase):
        return {
            "id": card_id,
            "member": member,
            "type": kind,
            "last_four": last_four,
            "status": status,
            "daily_limit": daily,
            "per_purchase_limit": per_purchase,
        }

    return [
        card("CARD-4001", "C001", "debit", "7821", "active", 2500.0, 1000.0),
        card("CARD-4002", "C001", "credit", "3345", "inactive", 5000.0, 2500.0),
        card("CARD-4003", "C002", "debit", "9012", "active", 1500.0, 500.0),
        card("CARD-4005", "C002", "credit", "5567", "frozen", 4000.0, 2000.0),
        card("CARD-4004", "C003", "credit", "6678", "active", 3000.0, 1500.0),
    ]


def _seed_transactions(conv) -> list[dict]:
    today = _today(conv)

    def txn(txn_id, card_id, days_ago, merchant, amount, status="posted"):
        return {
            "id": txn_id,
            "card_id": card_id,
            "date": (today - timedelta(days=days_ago)).isoformat(),
            "merchant": merchant,
            "amount": amount,
            "status": status,
        }

    return [
        txn("TXN-001", "CARD-4001", 1, "Amazon", 89.99),
        txn("TXN-002", "CARD-4001", 2, "Whole Foods", 67.43),
        txn("TXN-003", "CARD-4001", 3, "Shell Gas Station", 52.10),
        txn("TXN-004", "CARD-4001", 4, "Netflix", 15.99),
        txn("TXN-005", "CARD-4001", 5, "Unknown Merchant - Lagos", 347.82),
        txn("TXN-101", "CARD-4003", 1, "Uber", 24.50),
        txn("TXN-102", "CARD-4003", 3, "Starbucks", 6.75),
        txn("TXN-103", "CARD-4003", 5, "Apple.com", 999.00, "pending"),
        txn("TXN-201", "CARD-4004", 2, "Delta Airlines", 412.00),
        txn("TXN-202", "CARD-4004", 4, "Hilton Hotels", 189.00),
        txn("TXN-203", "CARD-4004", 6, "Suspicious Online Store", 799.99),
    ]


def _changes(conv) -> dict:
    """This call's changes, kept in conv.state: card updates by id, and disputes."""
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"cards": {}, "disputes": []}
        conv.state.mock_changes = changes
    return changes


def _update_card(conv, card_id: str, **fields) -> None:
    changes = _changes(conv)
    cards = dict(changes["cards"])
    cards[card_id] = {**cards.get(card_id, {}), **fields}
    conv.state.mock_changes = {**changes, "cards": cards}


def _normalise_phone(value) -> str:
    return idnv.normalize_phone(value)


# --- Members ----------------------------------------------------------------


def find_members_by_phone(conv, phone: str) -> list[dict]:
    """Every member on this phone number (an empty list when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_members_by_phone")
    digits = _normalise_phone(phone)
    return [dict(m) for m in _members() if m["phone"] == digits]


def strict_test_number(digits: str) -> bool:
    """A seeded number or an explicit no-account fixture: never a demo."""
    listed = [m["phone"] for m in _members()] + list(NO_ACCOUNT_NUMBERS)
    return digits in listed


def demo_member(conv, phone: str, dob: str, member_id: str) -> dict | None:
    """On mock data, the demo member for a number that matches no record: a copy of the first
    seeded member (its id, so its cards and transactions come with it), with the caller's number,
    date of birth and member ID, and no name (the check asks for none). None when the mock is
    off, the number is a strict test one, or a detail is missing."""
    digits = _normalise_phone(phone)
    if (
        not use_mock_api(conv)
        or not idnv.is_valid_phone(digits)
        or strict_test_number(digits)
    ):
        return None
    if not dob or not member_id:
        return None
    return {
        **_members()[0],
        "phone": digits,
        "dob": dob,
        "member_id": member_id,
        "first_name": "",
        "last_name": "",
        "demo": True,
    }


# --- Cards ------------------------------------------------------------------


def list_cards(conv, member_id: str) -> list[dict]:
    """The member's cards with this call's changes applied."""
    if not use_mock_api(conv):
        _real_api_missing("list_cards")
    updates = _changes(conv)["cards"]
    return [
        {**c, **updates.get(c["id"], {})}
        for c in _seed_cards()
        if c["member"] == member_id
    ]


def activate_card(conv, card_id: str) -> dict:
    if not use_mock_api(conv):
        _real_api_missing("activate_card")
    _update_card(conv, card_id, status="active")
    return {"card_id": card_id, "status": "active"}


def block_card(conv, card_id: str, reason: str) -> dict:
    """Blocks the card for good and orders a replacement to the address on file."""
    if not use_mock_api(conv):
        _real_api_missing("block_card")
    _update_card(conv, card_id, status="blocked", block_reason=reason)
    conv.log.info("Mock card block", card_id=card_id, reason=reason)
    return {"card_id": card_id, "status": "blocked", "replacement_ordered": True}


def freeze_card(conv, card_id: str) -> dict:
    """Stops the card being used until it's unfrozen. Nothing is reissued."""
    if not use_mock_api(conv):
        _real_api_missing("freeze_card")
    _update_card(conv, card_id, status="frozen")
    return {"card_id": card_id, "status": "frozen"}


def unfreeze_card(conv, card_id: str) -> dict:
    if not use_mock_api(conv):
        _real_api_missing("unfreeze_card")
    _update_card(conv, card_id, status="active")
    return {"card_id": card_id, "status": "active"}


def update_limits(
    conv, card_id: str, daily_limit: float, per_purchase_limit: float
) -> dict:
    if not use_mock_api(conv):
        _real_api_missing("update_limits")
    _update_card(
        conv, card_id, daily_limit=daily_limit, per_purchase_limit=per_purchase_limit
    )
    return {
        "card_id": card_id,
        "daily_limit": daily_limit,
        "per_purchase_limit": per_purchase_limit,
    }


# --- Transactions and disputes ----------------------------------------------


def recent_transactions(conv, card_ids: list[str]) -> list[dict]:
    """Recent transactions on these cards, newest first."""
    if not use_mock_api(conv):
        _real_api_missing("recent_transactions")
    txns = [dict(t) for t in _seed_transactions(conv) if t["card_id"] in card_ids]
    return sorted(txns, key=lambda t: t["date"], reverse=True)


def file_dispute(conv, transaction: dict, reason: str) -> dict:
    if not use_mock_api(conv):
        _real_api_missing("file_dispute")
    changes = _changes(conv)
    reference = f"DSP-{1000 + len(changes['disputes'])}"
    credit = (
        transaction["amount"]
        if transaction["amount"] >= PROVISIONAL_CREDIT_MINIMUM
        else 0.0
    )
    dispute = {
        "reference": reference,
        "transaction_id": transaction["id"],
        "reason": reason,
        "provisional_credit": credit,
    }
    conv.state.mock_changes = {**changes, "disputes": changes["disputes"] + [dispute]}
    return dict(dispute)


def disputed_transaction_ids(conv) -> list[str]:
    if not use_mock_api(conv):
        _real_api_missing("disputed_transaction_ids")
    return [d["transaction_id"] for d in _changes(conv)["disputes"]]
