"""Salon booking system client: clients, stylists' calendars, bookings and messages.

Every tool reads and writes through this module, so connecting the salon's booking software
(or a calendar) means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every change a call makes (new clients, bookings, moves, cancellations,
messages) in conv.state, so two test calls never see each other's changes. The seed data is
rebuilt on every read and never mutated.

Fixtures (dates are relative to the day of the call):
- Marcus Reed, 503-555-0148: a men's cut with Theo at 3pm on Theo's second working day after today
- Elena Ruiz, 503-555-0172: an all-over color with Imani at 9am on Imani's next working day
- Priya Nair, 503-555-0124: a client with nothing booked
- 201-555-0199: no client on file (the fail path)
- Any other number, on the mock only: a demo client (demo_client), so a test call verifies
  with any number and the name the caller gives
The first two hours of each stylist's working day are taken.
"""

import re
import uuid
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message, hours, idnv

LIVE_ENVS = connectors_message.LIVE_ENVS

# Numbers with no client on file, kept strict on the mock so the fail path can be tested.
NO_CLIENT_NUMBERS = ("2015550199",)
NAME_TITLES = {"mr", "mrs", "ms", "miss", "dr", "jr", "sr", "ii", "iii", "iv"}

# TEMPLATE: the mock calendar. The stylists, in the order "anyone" is offered, and the weekdays
# (Monday = 0) each one works.
STYLISTS = ["nadia", "theo", "imani", "rosa"]
STYLIST_DAYS = {
    "nadia": {1, 2, 3, 4, 5},
    "theo": {1, 2, 3, 4, 5},
    "imani": {2, 3, 4, 5},
    "rosa": {3, 4, 5},
}
SERVICE_MINUTES = {
    "womens_cut": 60, "mens_cut": 30, "child_cut": 30, "blowout": 45, "single_color": 90,
    "highlights": 150, "balayage": 180, "brows": 30, "color_consultation": 15,
}  # fmt: skip
BLOCKED_MINUTES = (
    120  # mock: the first two hours of each working day are already booked
)


@func_description("[UTIL] Salon booking system client, not callable directly")
def api_client(conv: Conversation):
    return "Salon booking system client module."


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
        f"{name}: connect your salon booking system here, or keep USE_MOCK_API on"
    )


def _kept_or_sent(conv, name: str, kind: str, fields: list) -> str | None:
    return connectors_message.send_or_raise(
        conv, name, kind, fields, use_mock_api(conv), _real_api_missing
    )


# --- Seed data --------------------------------------------------------------


def _today(conv=None) -> date:
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (AttributeError, TypeError, ValueError):
        return date.today()


def works_on(stylist: str, day: date) -> bool:
    return day.weekday() in STYLIST_DAYS.get(stylist, set())


def _working_days_ahead(stylist: str, start: date, n: int) -> date:
    day = start
    while n:
        day += timedelta(days=1)
        if works_on(stylist, day):
            n -= 1
    return day


def _clients() -> list[dict]:
    return [
        {
            "id": "C-001",
            "first_name": "Marcus",
            "last_name": "Reed",
            "phone": "5035550148",
        },
        {
            "id": "C-002",
            "first_name": "Elena",
            "last_name": "Ruiz",
            "phone": "5035550172",
        },
        {
            "id": "C-003",
            "first_name": "Priya",
            "last_name": "Nair",
            "phone": "5035550124",
        },
    ]


def _seed_bookings(conv=None) -> list[dict]:
    clients = {c["id"]: c for c in _clients()}
    today = _today(conv)

    def booking(bid, client_id, day, time, service, stylist):
        c = clients[client_id]
        return {
            "id": bid,
            "client_id": client_id,
            "first_name": c["first_name"],
            "last_name": c["last_name"],
            "phone": c["phone"],
            "service": service,
            "stylist": stylist,
            "date": day.isoformat(),
            "time": time,
        }

    return [
        booking("B-2041", "C-001", _working_days_ahead("theo", today, 2), "15:00", "mens_cut", "theo"),
        booking("B-2057", "C-002", _working_days_ahead("imani", today, 1), "09:00", "single_color", "imani"),
    ]  # fmt: skip


def _changes(conv) -> dict:
    """This call's new clients, bookings, moves, cancellations and messages."""
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {
            "clients": [],
            "created": [],
            "updated": {},
            "cancelled": [],
            "messages": [],
        }
        conv.state.mock_changes = changes
    return changes


def _save(conv, changes: dict) -> None:
    conv.state.mock_changes = changes


def _normalise_phone(value) -> str:
    return idnv.normalize_phone(value)


def _all_bookings(conv) -> list[dict]:
    changes = _changes(conv)
    live = []
    for b in _seed_bookings(conv) + [dict(x) for x in changes["created"]]:
        if b["id"] in changes["cancelled"]:
            continue
        live.append({**b, **changes["updated"].get(b["id"], {})})
    return live


# --- Clients ----------------------------------------------------------------


def find_clients_by_phone(conv, phone: str) -> list[dict]:
    """Every client on file with this phone number (an empty list when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_clients_by_phone")
    digits = _normalise_phone(phone)
    clients = _clients() + [dict(c) for c in _changes(conv)["clients"]]
    return [dict(c) for c in clients if c["phone"] == digits]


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


def demo_client(conv, phone: str, name: str) -> dict | None:
    """Mock only: the record for a number with no client on file, so a test caller verifies
    with any number. A copy of the first seed client (same id, so his men's cut come with it)
    under the caller's number and the name they gave. None for the no-client numbers and once
    the real system is connected."""
    digits = _normalise_phone(phone)
    if (
        not use_mock_api(conv)
        or not idnv.is_valid_phone(digits)
        or digits in NO_CLIENT_NUMBERS
    ):
        return None
    first, last = _name_parts(name)
    return {
        **_clients()[0],
        "first_name": first,
        "last_name": last,
        "phone": digits,
        "demo": True,
    }


def _client_for(conv, first_name: str, last_name: str, phone: str) -> dict:
    """The client on this phone with this name, added for the call if new."""
    wanted = (first_name.strip().lower(), last_name.strip().lower())
    for c in find_clients_by_phone(conv, phone):
        if (c["first_name"].lower(), c["last_name"].lower()) == wanted:
            return c
    client = {
        "id": f"C-{uuid.uuid4().hex[:6].upper()}",
        "first_name": first_name.strip(),
        "last_name": last_name.strip(),
        "phone": _normalise_phone(phone),
    }
    changes = _changes(conv)
    changes["clients"] = changes["clients"] + [client]
    _save(conv, changes)
    return dict(client)


# --- Calendar ---------------------------------------------------------------


def busy_ranges(
    conv, stylist: str, day: date, ignore_id: str = ""
) -> list[tuple[int, int]]:
    """(start, end) minutes already taken in this stylist's day."""
    if not use_mock_api(conv):
        _real_api_missing("busy_ranges")
    ranges = []
    shifts = hours.slot_shifts(conv, day)
    if shifts and works_on(stylist, day):
        opens = shifts[0][0]
        ranges.append((opens, opens + BLOCKED_MINUTES))
    for b in _all_bookings(conv):
        if (
            b["stylist"] == stylist
            and b["date"] == day.isoformat()
            and b["id"] != ignore_id
        ):
            h, m = b["time"].split(":")
            start = int(h) * 60 + int(m)
            ranges.append((start, start + SERVICE_MINUTES.get(b["service"], 60)))
    return ranges


# --- Bookings ---------------------------------------------------------------


def list_bookings(conv, client_id: str) -> list[dict]:
    """A client's upcoming bookings (today onwards), soonest first."""
    if not use_mock_api(conv):
        _real_api_missing("list_bookings")
    today = _today(conv).isoformat()
    upcoming = [
        b
        for b in _all_bookings(conv)
        if b["client_id"] == client_id and b["date"] >= today
    ]
    return sorted(upcoming, key=lambda b: (b["date"], b["time"]))


def get_booking(conv, booking_id: str) -> dict | None:
    if not use_mock_api(conv):
        _real_api_missing("get_booking")
    return next((b for b in _all_bookings(conv) if b["id"] == booking_id), None)


def create_booking(
    conv,
    client: dict,
    service: str,
    stylist: str,
    day: str,
    time: str,
    first_color: bool,
) -> dict:
    """Book a service for `client` ({first_name, last_name, phone})."""
    if not use_mock_api(conv):
        _real_api_missing("create_booking")
    record = _client_for(
        conv, client["first_name"], client["last_name"], client["phone"]
    )
    booking = {
        "id": f"B-{uuid.uuid4().hex[:6].upper()}",
        "client_id": record["id"],
        "first_name": record["first_name"],
        "last_name": record["last_name"],
        "phone": record["phone"],
        "service": service,
        "stylist": stylist,
        "date": day,
        "time": time,
        "first_color": first_color,
    }
    changes = _changes(conv)
    changes["created"] = changes["created"] + [booking]
    _save(conv, changes)
    return dict(booking)


def move_booking(conv, booking_id: str, day: str, time: str) -> dict | None:
    if not use_mock_api(conv):
        _real_api_missing("move_booking")
    changes = _changes(conv)
    updated = dict(changes["updated"])
    updated[booking_id] = {**updated.get(booking_id, {}), "date": day, "time": time}
    changes["updated"] = updated
    _save(conv, changes)
    return get_booking(conv, booking_id)


def cancel_booking(conv, booking_id: str, reason: str = "") -> bool:
    if not use_mock_api(conv):
        _real_api_missing("cancel_booking")
    changes = _changes(conv)
    changes["cancelled"] = changes["cancelled"] + [booking_id]
    _save(conv, changes)
    conv.log.info("Mock cancellation", booking_id=booking_id, reason=reason)
    return True


# --- Messages ---------------------------------------------------------------


def save_message(conv, message: dict) -> str:
    """Leave a message for the manager or the salon team. Returns its id."""
    sent = _kept_or_sent(
        conv,
        "save_message",
        "urgent" if message.get("urgent") else "message",
        [
            ("Reason", str(message.get("reason") or "").replace("_", " ")),
            ("From", message.get("name")),
            ("Number", message.get("phone")),
            ("Message", message.get("message")),
        ],
    )
    message = {**message, "delivered": sent}
    record = {"id": f"MSG-{uuid.uuid4().hex[:6].upper()}", **message}
    changes = _changes(conv)
    changes["messages"] = changes["messages"] + [record]
    _save(conv, changes)
    conv.log.info(
        "Mock message", reason=message.get("reason"), urgent=message.get("urgent")
    )
    return record["id"]
