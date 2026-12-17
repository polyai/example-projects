"""Agency system client: clients and policies, claim reports, messages, callbacks and leads.

Every tool reads and writes through this module, so connecting the agency management system
(Applied Epic, HawkSoft, EZLynx) or a CRM means replacing the bodies of the helpers below and
nothing else (functions/connector_flows.py lists what each flow needs).

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every claim, message, callback and lead a call makes in conv.state, so two test
calls never see each other's changes. The seed data is never mutated.

Fixtures (phone on the policy, date of birth, policy number). Never read any of it back before
the caller is verified.
- Elena Ruiz     614-555-0171  1986-04-12  A-20417 auto
- Chidi Okafor   614-555-0133  1979-09-03  H-31852 home
- Liam Brennan   614-555-0158  1990-07-04  A-20533 auto and H-31907 home
- Mark Kowalski  614-555-0147  1972-02-19  A-20688 auto
- Erin Delaney   614-555-0192  1983-06-15  H-32014 home
- 614-555-0199 and policy number X-00000: no policy

Lenient until go-live: on mock data, a policy number or phone number that matches no fixture
verifies under the name and date of birth the caller gives (demo_client): a copy of the demo
household, one car policy and one home policy, so a first test call passes with any details. The
fixtures above stay strict, so the fail paths can still be tried. With the mock off the real
lookup is strict.
"""

import re

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")

# One record per policy. member_id is the policy number (letters and digits only when compared).
_POLICIES = [
    ("Elena", "Ruiz", "6145550171", "1986-04-12", "A-20417", "auto"),
    ("Chidi", "Okafor", "6145550133", "1979-09-03", "H-31852", "home"),
    ("Liam", "Brennan", "6145550158", "1990-07-04", "A-20533", "auto"),
    ("Liam", "Brennan", "6145550158", "1990-07-04", "H-31907", "home"),
    ("Mark", "Kowalski", "6145550147", "1972-02-19", "A-20688", "auto"),
    ("Erin", "Delaney", "6145550192", "1983-06-15", "H-32014", "home"),
]
# Strict test identifiers with no policy, kept for the fail paths.
NO_POLICY_PHONES = ("6145550199",)
NO_POLICY_NUMBERS = ("X00000",)
# The demo household a lenient match gets: its policies, under the caller's own details.
DEMO_POLICIES = (("D-10001", "auto"), ("D-10002", "home"))


@func_description("[UTIL] Agency system client, not callable directly")
def api_client(conv: Conversation):
    return "Agency system client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your agency system here, or keep USE_MOCK_API on"
    )


def _record(row) -> dict:
    first, last, phone, dob, policy, kind = row
    return {
        "id": policy,
        "first_name": first,
        "last_name": last,
        "phone": phone,
        "dob": dob,
        "member_id": policy,
        "policy_number": policy,
        "policy_type": kind,
    }


def _digits(value) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return digits[1:] if len(digits) == 11 and digits.startswith("1") else digits


def _policy_key(value) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()


def find_policies_by_phone(conv, phone: str) -> list[dict]:
    """Every policy on this phone number (an empty list when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_policies_by_phone")
    digits = _digits(phone)
    return [_record(r) for r in _POLICIES if r[2] == digits]


def find_policy_by_number(conv, policy_number: str) -> list[dict]:
    """The policy with this number, as a one-item list (empty when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_policy_by_number")
    key = _policy_key(policy_number)
    return [_record(r) for r in _POLICIES if _policy_key(r[4]) == key]


def strict_test_identifier(phone: str = "", policy_number: str = "") -> bool:
    """A seeded phone or policy number, or an explicit no-policy fixture: never a demo."""
    phones = {r[2] for r in _POLICIES} | set(NO_POLICY_PHONES)
    numbers = {_policy_key(r[4]) for r in _POLICIES} | set(NO_POLICY_NUMBERS)
    return (bool(phone) and _digits(phone) in phones) or (
        bool(policy_number) and _policy_key(policy_number) in numbers
    )


def demo_client(conv, phone: str, policy_number: str, first: str, last: str, dob: str):
    """On mock data, the demo record for an identifier that matches no fixture: the demo
    household's first policy (the policy number the caller gave, if any), under the caller's
    own name and date of birth. None when the mock is off or the identifier is a strict test one."""
    if not use_mock_api(conv) or strict_test_identifier(phone, policy_number):
        return None
    number = str(policy_number or "").strip().upper() or DEMO_POLICIES[0][0]
    return {
        "id": "DEMO",
        "first_name": first,
        "last_name": last,
        "phone": _digits(phone),
        "dob": dob,
        "member_id": number,
        "policy_number": number,
        "policy_type": DEMO_POLICIES[0][1],
        "demo": True,
    }


def household_policies(conv, verified: dict) -> list[dict]:
    """The verified client's policies. A demo client has the demo household's car and home
    policies (the first under the number they gave); a real one every policy with the same
    phone number and date of birth as the record they verified with."""
    if verified.get("demo"):
        first = verified.get("policy_number") or DEMO_POLICIES[0][0]
        numbers = (
            [first, DEMO_POLICIES[1][0]] if first != DEMO_POLICIES[1][0] else [first]
        )
        return [
            {
                **verified,
                "id": n,
                "member_id": n,
                "policy_number": n,
                "policy_type": kind,
            }
            for n, (_, kind) in zip(numbers, DEMO_POLICIES, strict=False)
        ]
    by_phone = find_policies_by_phone(conv, verified.get("phone", ""))
    return [p for p in by_phone if p["dob"] == verified.get("dob")] or [verified]


def save_claim(conv, claim: dict) -> dict:
    """Save a first notice of loss and return it with its claim reference."""
    if not use_mock_api(conv):
        _real_api_missing("save_claim")
    reference = "CLM-" + "".join(ch for ch in claim["policy_number"] if ch.isdigit())
    saved = {**claim, "reference": reference}
    conv.state.mock_claims = list(conv.state.mock_claims or []) + [saved]
    return saved


def save_message(conv, message: dict) -> dict:
    """Save a message for the agency's team."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    saved = dict(message)
    conv.state.mock_messages = list(conv.state.mock_messages or []) + [saved]
    return saved


def booked_callbacks(conv) -> set[str]:
    """Callback starts already taken, as 'YYYY-MM-DD HH:MM' in the agency's time."""
    if not use_mock_api(conv):
        _real_api_missing("booked_callbacks")
    return {c["agency_time"] for c in conv.state.mock_callbacks or []}


def book_callback(conv, callback: dict) -> str:
    """Book a licensed agent's callback; returns its id."""
    if not use_mock_api(conv):
        _real_api_missing("book_callback")
    taken = list(conv.state.mock_callbacks or [])
    booked_id = f"CB-{len(taken) + 1:04d}"
    conv.state.mock_callbacks = taken + [{**callback, "id": booked_id}]
    return booked_id


def save_lead(conv, lead: dict) -> dict:
    """Save a new-business lead (a transfer's summary, or a follow-up request)."""
    if not use_mock_api(conv):
        _real_api_missing("save_lead")
    saved = dict(lead)
    conv.state.mock_leads = list(conv.state.mock_leads or []) + [saved]
    return saved
