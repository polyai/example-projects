"""Membership system API client: members, class bookings, freezes, cancellations, plan
changes, join links and messages for the club team.

Every tool reads and writes through this module, so connecting a real membership and
booking system means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real
  system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every change a call makes (bookings, trial classes, freezes,
cancellations, plan switches, messages) in conv.state, so two test calls never see each
other's changes. The seed data is rebuilt on every read and never mutated.

Members are looked up by phone number. Fixtures:
- Daniel Brooks, 303-555-0161: Anytime, billed on the 20th, no freeze months used
- Keisha Moore, 303-555-0174: Anytime, billed on the 5th, no freeze months used
- Tomas Herrera, 303-555-0183: Off-Peak, billed on the 1st, all 3 freeze months used
- Nina Alvarez, 303-555-0196: Anytime, billed on the 12th, 1 freeze month used
- Priya Shah, 303-555-0157: Anytime, billed on the 8th, all 3 freeze months used
- 201-555-0199: no member on file

Lenient until go-live: on the mock, any other number verifies under the name the caller gives
(demo_member: a copy of Daniel Brooks's Anytime membership, under their name and number), so a
first test call works with any details. The listed numbers stay strict test records for the
fail paths, and with the real system only real records verify.
"""

import re
import uuid

from _gen import *  # <AUTO GENERATED>
from functions import idnv

LIVE_ENVS = ("pre-release", "pre_release", "live")
NO_MEMBER_NUMBERS = ("2015550199",)
NAME_TITLES = {"mr", "mrs", "ms", "miss", "dr", "jr", "sr", "ii", "iii", "iv"}


@func_description("[UTIL] Membership system API client, not callable directly")
def api_client(conv: Conversation):
    return "Membership system API client module."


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
        f"{name}: connect your membership system API here, or keep USE_MOCK_API on"
    )


# --- Seed data --------------------------------------------------------------


def _members() -> list[dict]:
    def member(mid, first, last, phone, plan, billing_day, freeze_used):
        return {
            "id": mid,
            "first_name": first,
            "last_name": last,
            "phone": phone,
            "plan": plan,
            "billing_day": billing_day,
            "freeze_months_used": freeze_used,
            "status": "active",
        }

    return [
        member("M-1042", "Daniel", "Brooks", "3035550161", "anytime", 20, 0),
        member("M-1077", "Keisha", "Moore", "3035550174", "anytime", 5, 0),
        member("M-1093", "Tomas", "Herrera", "3035550183", "off_peak", 1, 3),
        member("M-1108", "Nina", "Alvarez", "3035550196", "anytime", 12, 1),
        member("M-1121", "Priya", "Shah", "3035550157", "anytime", 8, 3),
    ]


def _changes(conv) -> dict:
    """This call's bookings, trial classes, membership changes and messages."""
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"bookings": [], "members": {}, "messages": [], "texts": []}
        conv.state.mock_changes = changes
    return changes


def _save(conv, changes: dict) -> None:
    conv.state.mock_changes = changes


def _normalise_phone(value) -> str:
    return idnv.normalize_phone(value)


def _member(conv, member_id: str) -> dict | None:
    seed = next((m for m in _members() if m["id"] == member_id), None)
    if not seed:
        return None
    return {**seed, **_changes(conv)["members"].get(member_id, {})}


def _update_member(conv, member_id: str, fields: dict) -> dict | None:
    changes = _changes(conv)
    members = dict(changes["members"])
    members[member_id] = {**members.get(member_id, {}), **fields}
    changes["members"] = members
    _save(conv, changes)
    return _member(conv, member_id)


# --- Members ----------------------------------------------------------------


def find_members_by_phone(conv, phone: str) -> list[dict]:
    """Every member on file with this phone number (an empty list when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_members_by_phone")
    digits = _normalise_phone(phone)
    return [_member(conv, m["id"]) for m in _members() if m["phone"] == digits]


def strict_test_number(digits: str) -> bool:
    """A seeded member's number or the explicit no-member fixture: never a demo."""
    return digits in [m["phone"] for m in _members()] + list(NO_MEMBER_NUMBERS)


def _name_parts(name: str) -> tuple[str, str]:
    """('Sam', 'Lee') from 'Sam Lee'; ('', 'Lee') from 'Lee'; ('', '') when no name yet."""
    words = [
        w
        for w in re.findall(r"[A-Za-z][A-Za-z'-]*", str(name or ""))
        if w.lower() not in NAME_TITLES
    ]
    words = [w[:1].upper() + w[1:] for w in words]
    if not words:
        return "", ""
    return (words[0] if len(words) > 1 else ""), words[-1]


DEMO_ID = "M-1042"  # Daniel Brooks: Anytime, billed on the 20th, no freeze months used


def demo_member(conv, phone: str, name: str) -> dict | None:
    """On mock data, the demo membership for a number that matches no record: a copy of the
    first seeded member (its id, so freezes and cancellations land on it), with the caller's
    number and the name they gave. None when the mock is off, the number isn't a full one, or
    it is a strict test number."""
    digits = _normalise_phone(phone)
    if (
        not use_mock_api(conv)
        or not idnv.is_valid_phone(digits)
        or strict_test_number(digits)
    ):
        return None
    first, last = _name_parts(name)
    return {
        **(_member(conv, DEMO_ID) or {}),
        "phone": digits,
        "first_name": first,
        "last_name": last,
        "demo": True,
    }


def get_member(conv, member_id: str) -> dict | None:
    if not use_mock_api(conv):
        _real_api_missing("get_member")
    return _member(conv, member_id)


def freeze_membership(
    conv, member_id: str, months: int, starts: str, resumes: str
) -> dict:
    if not use_mock_api(conv):
        _real_api_missing("freeze_membership")
    member = _member(conv, member_id) or {}
    return _update_member(
        conv,
        member_id,
        {
            "status": "frozen",
            "freeze_months_used": int(member.get("freeze_months_used", 0)) + months,
            "freeze_starts": starts,
            "billing_resumes": resumes,
        },
    )


def cancel_membership(conv, member_id: str, access_until: str) -> dict:
    if not use_mock_api(conv):
        _real_api_missing("cancel_membership")
    conv.log.info("Mock cancellation", member_id=member_id)
    return _update_member(
        conv, member_id, {"status": "cancelled", "access_until": access_until}
    )


def switch_plan(conv, member_id: str, plan: str, starts: str) -> dict:
    if not use_mock_api(conv):
        _real_api_missing("switch_plan")
    return _update_member(conv, member_id, {"plan": plan, "plan_starts": starts})


# --- Class bookings ---------------------------------------------------------


def bookings_on(conv, class_type: str, day: str, time: str) -> list[dict]:
    """This call's bookings for one class."""
    if not use_mock_api(conv):
        _real_api_missing("bookings_on")
    return [
        b
        for b in _changes(conv)["bookings"]
        if (b["class_type"], b["date"], b["time"]) == (class_type, day, time)
    ]


def trial_used(conv, phone: str) -> bool:
    """Has this number already had its trial class?"""
    if not use_mock_api(conv):
        _real_api_missing("trial_used")
    digits = _normalise_phone(phone)
    return any(b["trial"] and b["phone"] == digits for b in _changes(conv)["bookings"])


def book_class(conv, booking: dict) -> dict:
    """booking: {class_type, date, time, trial, member_id, name, phone}."""
    if not use_mock_api(conv):
        _real_api_missing("book_class")
    record = {"id": f"BK-{uuid.uuid4().hex[:6].upper()}", **booking}
    record["phone"] = _normalise_phone(record.get("phone"))
    changes = _changes(conv)
    changes["bookings"] = changes["bookings"] + [record]
    _save(conv, changes)
    return dict(record)


def get_booking(conv, booking_id: str) -> dict | None:
    return next(
        (dict(b) for b in _changes(conv)["bookings"] if b["id"] == booking_id), None
    )


# --- Join links and messages --------------------------------------------------


def record_join_link(conv, plan: str, phone: str) -> str:
    """Log that a join link was texted (the text itself goes out in send_join_link)."""
    if not use_mock_api(conv):
        _real_api_missing("record_join_link")
    record = {"id": f"TX-{uuid.uuid4().hex[:6].upper()}", "plan": plan, "phone": phone}
    changes = _changes(conv)
    changes["texts"] = changes["texts"] + [record]
    _save(conv, changes)
    return record["id"]


def save_message(conv, message: dict) -> str:
    """Leave a message for the club team. Returns its id."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    record = {"id": f"MSG-{uuid.uuid4().hex[:6].upper()}", **message}
    changes = _changes(conv)
    changes["messages"] = changes["messages"] + [record]
    _save(conv, changes)
    conv.log.info(
        "Mock message", topic=message.get("topic"), urgent=message.get("urgent")
    )
    return record["id"]
