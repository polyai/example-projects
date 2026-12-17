"""Booking system API client: clients, consultations, deposit links and team messages.

Every tool reads and writes through this module, so connecting a real booking
system and payment-link service means replacing the bodies of the helpers below
and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a
  real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every change a call makes (new clients, bookings, moves,
cancellations, deposit links, messages) in conv.state, so two test calls never see
each other's changes. The seed data is rebuilt on every read and never mutated.

Fixtures (dates are relative to the day of the call):
- Hannah Price, 720-555-0147: a skin consultation at 3pm on the next day the spa is
  open (today, if it's open today)
- Priya Shah, 720-555-0163: existing client, nothing booked
- 201-555-0199: no client on file (the fail path)
- Any other number, on the mock only: a demo client (demo_client), so a test call verifies
  with any number and the name the caller gives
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


@func_description("[UTIL] Booking system API client, not callable directly")
def api_client(conv: Conversation):
    return "Booking system API client module."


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
        f"{name}: connect your booking system here, or keep USE_MOCK_API on"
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


def _next_open_day(conv, start: date) -> date:
    """The first day from `start` the spa is open; `start` when the hours aren't known."""
    for offset in range(8):
        day = start + timedelta(days=offset)
        shifts = hours.shifts_on(conv, day) if conv is not None else None
        if shifts is None or shifts:
            return day
    return start


def _clients() -> list[dict]:
    return [
        {
            "id": "C-001",
            "first_name": "Hannah",
            "last_name": "Price",
            "phone": "7205550147",
        },
        {
            "id": "C-002",
            "first_name": "Priya",
            "last_name": "Shah",
            "phone": "7205550163",
        },
    ]


def _seed_bookings(conv=None) -> list[dict]:
    clients = {c["id"]: c for c in _clients()}

    def booking(bid, client_id, day, time, kind):
        c = clients[client_id]
        return {
            "id": bid,
            "client_id": client_id,
            "first_name": c["first_name"],
            "last_name": c["last_name"],
            "phone": c["phone"],
            "consultation_type": kind,
            "date": day.isoformat(),
            "time": time,
        }

    day = _next_open_day(conv, _today(conv))
    return [booking("BK-001", "C-001", day, "15:00", "skin")]


def _changes(conv) -> dict:
    """This call's new clients, bookings, moves, cancellations, links and messages."""
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {
            "clients": [],
            "created": [],
            "updated": {},
            "cancelled": [],
            "links": [],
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
    with any number. A copy of the first seed client (same id, so her skin consultation come with it)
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


# --- Consultations ----------------------------------------------------------


def list_bookings(conv, client_id: str) -> list[dict]:
    """A client's upcoming consultations (today onwards), soonest first."""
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


def taken_times(conv, kind: str, day: date, ignore_id: str = "") -> set[str]:
    """Start times already booked on `day` for this consultation type's provider."""
    if not use_mock_api(conv):
        _real_api_missing("taken_times")
    return {
        b["time"]
        for b in _all_bookings(conv)
        if b["date"] == day.isoformat()
        and b["consultation_type"] == kind
        and b["id"] != ignore_id
    }


def create_booking(
    conv, client: dict, kind: str, concern: str, day: str, time: str
) -> dict:
    """Book a consultation for `client` ({first_name, last_name, phone})."""
    if not use_mock_api(conv):
        _real_api_missing("create_booking")
    record = _client_for(
        conv, client["first_name"], client["last_name"], client["phone"]
    )
    booking = {
        "id": f"BK-{uuid.uuid4().hex[:6].upper()}",
        "client_id": record["id"],
        "first_name": record["first_name"],
        "last_name": record["last_name"],
        "phone": record["phone"],
        "consultation_type": kind,
        "concern": concern,
        "date": day,
        "time": time,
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


def send_deposit_link(conv, booking_id: str, phone: str, amount_dollars: int) -> bool:
    """Text the deposit payment link for a booking. The mock records it and sends nothing."""
    if not use_mock_api(conv):
        _real_api_missing("send_deposit_link")
    changes = _changes(conv)
    changes["links"] = changes["links"] + [
        {
            "booking_id": booking_id,
            "phone": _normalise_phone(phone),
            "amount": amount_dollars,
        }
    ]
    _save(conv, changes)
    conv.log.info("Mock deposit link", booking_id=booking_id)
    return True


# --- Messages ---------------------------------------------------------------


def save_message(conv, message: dict) -> str:
    """Leave a message for the team. Returns its id."""
    sent = _kept_or_sent(
        conv,
        "save_message",
        "urgent" if message.get("urgent") else "message",
        [
            ("Topic", str(message.get("topic") or "").replace("_", " ")),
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
        "Mock message", topic=message.get("topic"), urgent=message.get("urgent")
    )
    return record["id"]
