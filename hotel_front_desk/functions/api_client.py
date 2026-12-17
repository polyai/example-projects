"""Hotel property management system (PMS) client: guests, rates, reservations, stays in house,
housekeeping, messages and urgent alerts.

Every tool reads and writes through this module, so connecting the hotel's PMS (Cloudbeds,
Mews, Opera and so on) and its housekeeping app means replacing the bodies of
the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every change a call makes (cancellations, late checkouts, housekeeping requests,
messages, alerts) in conv.state, so two test calls never see each other's changes. The
seed data is rebuilt on every read and never mutated.

Fixtures (dates are relative to the day of the call):
- Mark Daniels, 912-555-0147: CW40217, King, arriving tomorrow for 2 nights (past the free
  cancellation deadline)
- Laura Fischer, 912-555-0133: CW40431, Courtyard Suite, arriving the coming Friday for 2 nights
- Ana Morales, 912-555-0166: CW40388, Double Queen, arriving in 10 days for 3 nights
- Rosa Alvarez, 912-555-0118: in room 214, checking out tomorrow
- James Okafor, 912-555-0124: in room 318, checking out on the next weekday (Monday to Friday)
  after today, so a paid late checkout can always be tried
- Liam Brennan, 912-555-0175: in room 381, checking out tomorrow
- Kim Nguyen, 912-555-0188: in room 405, checking out the coming Saturday
- 201-555-0199: no guest on file (stays strict on the mock: a miss)
- Any other number, on the mock only: the demo guest (demo_guest), under the name the caller
  gives, with a King reservation arriving in 10 days (free to cancel) and a stay in house
  checking out tomorrow, in whatever room number the caller gives. Lenient until go-live: the
  first test call passes with any details.
- Booking references: the fixture reservations' ids find their guest; on the mock any other
  reference finds the demo guest. With the real system, only real reservations.
Every room type is available on every date in the mock.
"""

import re
import uuid
from datetime import date, timedelta
from typing import Any

from _gen import *  # <AUTO GENERATED>
from functions import idnv

LIVE_ENVS = ("pre-release", "pre_release", "live")

# TEMPLATE: the room types and nightly rates before taxes as the PMS knows them (Sunday to
# Thursday nights, Friday and Saturday nights). Cheapest first: a caller with no preference is
# quoted the cheapest room that fits.
ROOMS: dict[str, dict[str, Any]] = {
    "king": {"label": "King", "max_guests": 2, "weekday": 189, "weekend": 239},
    "double_queen": {
        "label": "Double Queen",
        "max_guests": 4,
        "weekday": 209,
        "weekend": 259,
    },
    "suite": {
        "label": "Courtyard Suite",
        "max_guests": 4,
        "weekday": 299,
        "weekend": 349,
    },
}
WEEKEND_NIGHTS = (4, 5)  # Friday and Saturday nights (Monday = 0)


@func_description("[UTIL] Hotel PMS client, not callable directly")
def api_client(conv: Conversation):
    return "Hotel PMS client module."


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
        f"{name}: connect your property management system here, or keep USE_MOCK_API on"
    )


# --- Seed data --------------------------------------------------------------


def _today(conv=None) -> date:
    if conv is None:
        return date.today()
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (AttributeError, TypeError, ValueError):
        return date.today()


def _coming(today: date, weekday: int) -> date:
    """The next given weekday (Monday = 0) after today."""
    return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)


def _next_weekday(today: date) -> date:
    """The next Monday-to-Friday day after today."""
    day = today + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def _guests() -> list[dict]:
    return [
        {
            "id": "G-001",
            "first_name": "Mark",
            "last_name": "Daniels",
            "phone": "9125550147",
        },
        {
            "id": "G-002",
            "first_name": "Laura",
            "last_name": "Fischer",
            "phone": "9125550133",
        },
        {
            "id": "G-003",
            "first_name": "Ana",
            "last_name": "Morales",
            "phone": "9125550166",
        },
        {
            "id": "G-004",
            "first_name": "Rosa",
            "last_name": "Alvarez",
            "phone": "9125550118",
        },
        {
            "id": "G-005",
            "first_name": "James",
            "last_name": "Okafor",
            "phone": "9125550124",
        },
        {
            "id": "G-006",
            "first_name": "Liam",
            "last_name": "Brennan",
            "phone": "9125550175",
        },
        {
            "id": "G-007",
            "first_name": "Kim",
            "last_name": "Nguyen",
            "phone": "9125550188",
        },
    ]


# Numbers that never find a guest, on the mock too: the template's fail-path fixtures.
NO_GUEST_NUMBERS = ("2015550199",)
DEMO_GUEST_ID = "G-DEMO"
# The number a demo guest found by booking reference is filed under (never said): the internal
# US testing number.
DEMO_PHONE = "3159969220"


def _seed_reservations(conv=None) -> list[dict]:
    t = _today(conv)
    return [
        {"id": "CW40217", "guest_id": "G-001", "arrival": (t + timedelta(days=1)).isoformat(), "nights": 2, "room": "king"},
        {"id": "CW40431", "guest_id": "G-002", "arrival": _coming(t, 4).isoformat(), "nights": 2, "room": "suite"},
        {"id": "CW40388", "guest_id": "G-003", "arrival": (t + timedelta(days=10)).isoformat(), "nights": 3, "room": "double_queen"},
        {"id": "CW40500", "guest_id": DEMO_GUEST_ID, "arrival": (t + timedelta(days=10)).isoformat(), "nights": 2, "room": "king"},
    ]  # fmt: skip


def _seed_stays(conv=None) -> list[dict]:
    t = _today(conv)
    tomorrow = (t + timedelta(days=1)).isoformat()
    return [
        {"id": "S-214", "guest_id": "G-004", "room_number": "214", "checkout": tomorrow},
        {"id": "S-318", "guest_id": "G-005", "room_number": "318", "checkout": _next_weekday(t).isoformat()},
        {"id": "S-381", "guest_id": "G-006", "room_number": "381", "checkout": tomorrow},
        {"id": "S-405", "guest_id": "G-007", "room_number": "405", "checkout": _coming(t, 5).isoformat()},
        # The demo guest's room is whatever room number the caller gives (stays.room_matches).
        {"id": "S-DEMO", "guest_id": DEMO_GUEST_ID, "room_number": "", "checkout": tomorrow},
    ]  # fmt: skip


def _changes(conv) -> dict:
    """This call's cancellations, late checkouts, requests, messages and alerts."""
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {
            "cancelled": [],
            "checkout_times": {},
            "housekeeping": [],
            "messages": [],
            "alerts": [],
        }
        conv.state.mock_changes = changes
    return changes


def _add(conv, key: str, record: dict) -> dict:
    changes = _changes(conv)
    changes[key] = changes[key] + [record]
    conv.state.mock_changes = changes
    return record


def _normalise_phone(value) -> str:
    return idnv.normalize_phone(value)


NAME_TITLES = {"mr", "mrs", "ms", "miss", "dr", "jr", "sr", "ii", "iii", "iv"}


def name_parts(name: str) -> tuple[str, str]:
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


def normalize_reference(value) -> str:
    """A booking reference as the model passes it, letters and digits ('CW40217', 'cw-40217')
    -> 'CW40217'. Spaces and hyphens are dropped; nothing else is changed."""
    return "".join(c for c in str(value or "").upper() if c.isalnum())


# --- Guests -------------------------------------------------------------------


def find_guests_by_phone(conv, phone: str) -> list[dict]:
    """Every guest on file with this phone number (an empty list when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_guests_by_phone")
    digits = _normalise_phone(phone)
    return [dict(g) for g in _guests() if g["phone"] == digits]


def demo_guest(conv, phone: str, name: str) -> dict | None:
    """Mock only: the guest for a number with no guest on file, so a test caller verifies with
    any number, under the name they gave. None for the no-guest numbers and off the mock."""
    digits = _normalise_phone(phone)
    if (
        not use_mock_api(conv)
        or not idnv.is_valid_phone(digits)
        or digits in NO_GUEST_NUMBERS
    ):
        return None
    first, last = name_parts(name)
    return {
        "id": DEMO_GUEST_ID,
        "first_name": first,
        "last_name": last,
        "phone": digits,
        "demo": True,
    }


def guest_phone_for_reference(conv, reference: str) -> str:
    """The phone number on the reservation with this booking reference, or '' if there's none.
    On the mock an unknown, well-formed reference (letters and digits, 5 to 12 characters) finds
    the demo guest. The number is only used to look the guest up; it is never said."""
    ref = normalize_reference(reference)
    if not ref:
        return ""
    if not use_mock_api(conv):
        _real_api_missing("guest_phone_for_reference")
    reservation = next((r for r in _seed_reservations(conv) if r["id"] == ref), None)
    if reservation:
        guest = next((g for g in _guests() if g["id"] == reservation["guest_id"]), None)
        if guest:
            return guest["phone"]
    if re.fullmatch(r"[A-Z0-9]{5,12}", ref) and re.search(r"\d", ref):
        return DEMO_PHONE
    return ""


# --- Rates --------------------------------------------------------------------


def nightly_rates(conv, room: str, check_in: date, nights: int) -> list[int]:
    """The rate for each night of the stay, before taxes. Every room is free in the mock."""
    if not use_mock_api(conv):
        _real_api_missing("nightly_rates")
    info = ROOMS[room]
    return [
        info["weekend"] if (check_in + timedelta(days=i)).weekday() in WEEKEND_NIGHTS else info["weekday"]
        for i in range(nights)
    ]  # fmt: skip


# --- Reservations -------------------------------------------------------------


def list_reservations(conv, guest_id: str) -> list[dict]:
    """A guest's upcoming reservations (arriving today or later), soonest first."""
    if not use_mock_api(conv):
        _real_api_missing("list_reservations")
    today = _today(conv).isoformat()
    cancelled = _changes(conv)["cancelled"]
    return sorted(
        (
            dict(r)
            for r in _seed_reservations(conv)
            if r["guest_id"] == guest_id
            and r["arrival"] >= today
            and r["id"] not in cancelled
        ),
        key=lambda r: r["arrival"],
    )


def cancel_reservation(conv, reservation_id: str) -> bool:
    if not use_mock_api(conv):
        _real_api_missing("cancel_reservation")
    changes = _changes(conv)
    changes["cancelled"] = changes["cancelled"] + [reservation_id]
    conv.state.mock_changes = changes
    conv.log.info("Mock cancellation", reservation_id=reservation_id)
    return True


# --- Stays in house -----------------------------------------------------------


def current_stay(conv, guest_id: str) -> dict | None:
    """The guest's stay in house now, with any late checkout already set, or None."""
    if not use_mock_api(conv):
        _real_api_missing("current_stay")
    for s in _seed_stays(conv):
        if s["guest_id"] == guest_id:
            stay = dict(s)
            stay["checkout_time"] = _changes(conv)["checkout_times"].get(s["id"], "")
            return stay
    return None


def set_checkout_time(conv, stay_id: str, hhmm: str) -> bool:
    if not use_mock_api(conv):
        _real_api_missing("set_checkout_time")
    changes = _changes(conv)
    changes["checkout_times"] = {**changes["checkout_times"], stay_id: hhmm}
    conv.state.mock_changes = changes
    return True


def request_housekeeping(conv, stay_id: str, items: list[str], timing: str) -> str:
    """Open a housekeeping ticket for a room. Returns the ticket id."""
    if not use_mock_api(conv):
        _real_api_missing("request_housekeeping")
    record = {
        "id": f"HK-{uuid.uuid4().hex[:6].upper()}",
        "stay_id": stay_id,
        "items": items,
        "timing": timing,
    }
    return _add(conv, "housekeeping", record)["id"]


# --- Messages and alerts ------------------------------------------------------


def save_message(conv, message: dict) -> str:
    """Leave a message for the front desk. Returns its id."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    record = _add(
        conv, "messages", {"id": f"MSG-{uuid.uuid4().hex[:6].upper()}", **message}
    )
    conv.log.info("Mock message", reason=message.get("reason"))
    return record["id"]


def flag_urgent(conv, details: dict) -> str:
    """Raise an urgent alert for the front desk team. Returns its id."""
    if not use_mock_api(conv):
        _real_api_missing("flag_urgent")
    record = _add(
        conv, "alerts", {"id": f"ALERT-{uuid.uuid4().hex[:6].upper()}", **details}
    )
    conv.log.info("Mock urgent alert", alert_id=record["id"])
    return record["id"]
