"""Shop management API client: customers, repair orders, service bookings and messages.

Every tool reads and writes through this module, so connecting a real shop management
system means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real
  system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every change a call makes (bookings, tow-ins, messages) in conv.state, so
two test calls never see each other's changes. The seed data is rebuilt on every read and
never mutated.

Customers are looked up by phone number. Fixtures (dates are relative to the day of the
call):
- Dana Brennan, 303-555-0131: order 4420, ready for pickup since 3pm yesterday, 412 dollars
- Luis Alvarez, 303-555-0117: order 4417, waiting for a water pump, ready tomorrow by 5pm
- Ada Okafor, 720-555-0123: order 4423, estimate for brake pads and rotors awaiting approval
- 201-555-0199: no customer on file
- Any other number, on the mock only: a demo customer (demo_customer) under the name the caller
  gives, with Dana Brennan's order, so a first test call verifies with any details.
"""

import re
import uuid
import zlib
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import idnv

LIVE_ENVS = ("pre-release", "pre_release", "live")
# Numbers that never find a customer, even on the mock (the fail path).
NO_CUSTOMER_NUMBERS = ("2015550199",)
NAME_TITLES = ("mr", "mrs", "ms", "miss", "dr", "mx")


@func_description("[UTIL] Shop management API client, not callable directly")
def api_client(conv: Conversation):
    return "Shop management API client module."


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
        f"{name}: connect your shop management API here, or keep USE_MOCK_API on"
    )


# --- Seed data --------------------------------------------------------------


def _today(conv=None) -> date:
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (AttributeError, TypeError, ValueError):
        return date.today()


def _customers() -> list[dict]:
    return [
        {
            "id": "C-001",
            "first_name": "Dana",
            "last_name": "Brennan",
            "phone": "3035550131",
        },
        {
            "id": "C-002",
            "first_name": "Luis",
            "last_name": "Alvarez",
            "phone": "3035550117",
        },
        {
            "id": "C-003",
            "first_name": "Ada",
            "last_name": "Okafor",
            "phone": "7205550123",
        },
    ]


def _orders(conv=None) -> list[dict]:
    """Open repair orders. `status` is what the caller is told, as facts for the agent."""
    today = _today(conv)
    yesterday = (today - timedelta(days=1)).strftime("%A")
    tomorrow = (today + timedelta(days=1)).strftime("%A")
    return [
        {
            "number": "4420",
            "customer_id": "C-001",
            "vehicle": "2018 Subaru Outback",
            "state": "ready",
            "status": f"ready for pickup since 3pm yesterday, {yesterday}; the total is 412 dollars",
        },
        {
            "number": "4417",
            "customer_id": "C-002",
            "vehicle": "2014 Ford Focus",
            "state": "in_progress",
            "status": f"waiting for a water pump part; it should be ready tomorrow, {tomorrow}, by 5pm",
        },
        {
            "number": "4423",
            "customer_id": "C-003",
            "vehicle": "2020 Honda CR-V",
            "state": "estimate",
            "status": (
                "the estimate is ready: brake pads and rotors, 540 dollars, waiting for the "
                "customer's approval"
            ),
        },
    ]


def _changes(conv) -> dict:
    """This call's bookings and messages."""
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"bookings": [], "messages": []}
        conv.state.mock_changes = changes
    return changes


def _save(conv, changes: dict) -> None:
    conv.state.mock_changes = changes


def _normalise_phone(value) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


# --- Customers and repair orders ------------------------------------------


def find_customers_by_phone(conv, phone: str) -> list[dict]:
    """Every customer on file with this phone number (an empty list when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_customers_by_phone")
    digits = _normalise_phone(phone)
    return [dict(c) for c in _customers() if c["phone"] == digits]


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


def demo_customer(conv, phone: str, name: str) -> dict | None:
    """Mock only: the record for a number with no customer on file, so a test caller verifies
    with any number. A copy of the first seed customer (same id, so her repair order comes with
    it) under the caller's number and the name they gave. None for the no-customer numbers."""
    digits = _normalise_phone(phone)
    if (
        not use_mock_api(conv)
        or not idnv.is_valid_phone(digits)
        or digits in NO_CUSTOMER_NUMBERS
    ):
        return None
    first, last = _name_parts(name)
    return {
        **_customers()[0],
        "first_name": first,
        "last_name": last,
        "phone": digits,
        "demo": True,
    }


def list_repair_orders(conv, customer_id: str) -> list[dict]:
    """A customer's open repair orders."""
    if not use_mock_api(conv):
        _real_api_missing("list_repair_orders")
    return [dict(o) for o in _orders(conv) if o["customer_id"] == customer_id]


# --- Service bookings ---------------------------------------------------------


def taken_times(conv, day: date) -> set[str]:
    """Start times already booked on `day`. Mock calendar: a slot is taken when the day of
    the month plus the hour (24h) is divisible by 3, plus anything booked on this call."""
    if not use_mock_api(conv):
        _real_api_missing("taken_times")
    taken = {f"{h:02d}:00" for h in range(24) if (day.day + h) % 3 == 0}
    for b in _changes(conv)["bookings"]:
        if b.get("date") == day.isoformat():
            taken.add(b["time"])
    return taken


def _code(key: str) -> str:
    return str(zlib.crc32(key.encode()) % 9000 + 1000)


def create_booking(conv, booking: dict) -> dict:
    """Book a service or a tow-in. booking: {kind: 'service'|'tow_in', name, phone, vehicle,
    and for a service: service, arrival, ride, concern, date, time; for a tow-in:
    warning_sign}. Returns the record with its `code` (four digits)."""
    if not use_mock_api(conv):
        _real_api_missing("create_booking")
    key = "|".join(str(booking.get(k, "")) for k in ("kind", "date", "time", "phone"))
    record = {"id": f"BK-{uuid.uuid4().hex[:6].upper()}", "code": _code(key), **booking}
    changes = _changes(conv)
    changes["bookings"] = changes["bookings"] + [record]
    _save(conv, changes)
    conv.log.info("Mock booking", kind=booking.get("kind"), booking_id=record["id"])
    return dict(record)


def get_booking(conv, booking_id: str) -> dict | None:
    if not use_mock_api(conv):
        _real_api_missing("get_booking")
    return next(
        (dict(b) for b in _changes(conv)["bookings"] if b["id"] == booking_id), None
    )


# --- Messages ---------------------------------------------------------------


def save_message(conv, message: dict) -> str:
    """Leave a message for the service team. Returns its id."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    record = {"id": f"MSG-{uuid.uuid4().hex[:6].upper()}", **message}
    changes = _changes(conv)
    changes["messages"] = changes["messages"] + [record]
    _save(conv, changes)
    conv.log.info("Mock message", topic=message.get("topic"))
    return record["id"]
