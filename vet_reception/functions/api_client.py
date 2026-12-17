"""Clinic management API client: clients, pets, appointments and messages for the team.

Every tool reads and writes through this module, so connecting a real practice
management system means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a
  real system;
- pre-release and live use the mock until the real API is connected and
  `USE_MOCK_API` below is set to False.

The mock keeps every change a call makes (new clients, bookings, moves,
cancellations, messages) in conv.state, so two test calls never see each other's
changes. The seed data is rebuilt on every read and never mutated.

Records are looked up by the owner's phone number. Fixtures (dates are relative to
the day of the call):
- Heather Quinn, 503-555-0119: cat Mochi, checkup 4 months ago; a checkup on the
  second weekday after today, 10am
- Greg Foster, 503-555-0124: dog Biscuit, last checkup 18 months ago; nothing booked
- 201-555-0199: no client on file (the fail path)
- Any other number, on the mock only: a demo client (demo_client), so a test call verifies
  with any number and the name the caller gives
"""

import re
import uuid
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message, idnv

LIVE_ENVS = connectors_message.LIVE_ENVS

# Numbers with no client on file, kept strict on the mock so the fail path can be tested.
NO_CLIENT_NUMBERS = ("2015550199",)
NAME_TITLES = {"mr", "mrs", "ms", "miss", "dr", "jr", "sr", "ii", "iii", "iv"}


@func_description("[UTIL] Clinic management API client, not callable directly")
def api_client(conv: Conversation):
    return "Clinic management API client module."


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
        f"{name}: connect your clinic management API here, or keep USE_MOCK_API on"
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


def _weekdays_ahead(start: date, n: int) -> date:
    day = start
    while n:
        day += timedelta(days=1)
        if day.weekday() < 5:
            n -= 1
    return day


def _clients() -> list[dict]:
    return [
        {
            "id": "C-001",
            "first_name": "Heather",
            "last_name": "Quinn",
            "phone": "5035550119",
            "pets": [
                {"name": "Mochi", "species": "cat", "last_exam_months": 4},
            ],
        },
        {
            "id": "C-002",
            "first_name": "Greg",
            "last_name": "Foster",
            "phone": "5035550124",
            "pets": [
                {"name": "Biscuit", "species": "dog", "last_exam_months": 18},
            ],
        },
    ]


def _seed_appointments(conv=None) -> list[dict]:
    clients = {c["id"]: c for c in _clients()}

    def appointment(aid, client_id, pet, day, time, visit_type):
        c = clients[client_id]
        return {
            "id": aid,
            "client_id": client_id,
            "first_name": c["first_name"],
            "last_name": c["last_name"],
            "phone": c["phone"],
            "pet_name": pet,
            "visit_type": visit_type,
            "date": day.isoformat(),
            "time": time,
        }

    return [
        appointment(
            "APT-001",
            "C-001",
            "Mochi",
            _weekdays_ahead(_today(conv), 2),
            "10:00",
            "wellness_exam",
        )
    ]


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


def _all_appointments(conv) -> list[dict]:
    changes = _changes(conv)
    live = []
    for a in _seed_appointments(conv) + [dict(x) for x in changes["created"]]:
        if a["id"] in changes["cancelled"]:
            continue
        live.append({**a, **changes["updated"].get(a["id"], {})})
    return live


# --- Clients and pets -------------------------------------------------------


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
    with any number. A copy of the first seed client (same id, so her pet and appointment come
    with it) under the caller's number and the name they gave. None for the no-client numbers
    and once the real system is connected."""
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


def find_pet(client: dict | None, pet_name: str) -> dict | None:
    """The client's pet with this name (allowing for case), or None."""
    wanted = str(pet_name or "").strip().lower()
    for pet in (client or {}).get("pets") or []:
        if pet["name"].lower() == wanted:
            return dict(pet)
    return None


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
        "pets": [],
    }
    changes = _changes(conv)
    changes["clients"] = changes["clients"] + [client]
    _save(conv, changes)
    return dict(client)


# --- Appointments -----------------------------------------------------------


def list_appointments(conv, client_id: str) -> list[dict]:
    """A client's upcoming appointments (today onwards), soonest first."""
    if not use_mock_api(conv):
        _real_api_missing("list_appointments")
    today = _today(conv).isoformat()
    upcoming = [
        a
        for a in _all_appointments(conv)
        if a["client_id"] == client_id and a["date"] >= today
    ]
    return sorted(upcoming, key=lambda a: (a["date"], a["time"]))


def get_appointment(conv, appointment_id: str) -> dict | None:
    if not use_mock_api(conv):
        _real_api_missing("get_appointment")
    return next((a for a in _all_appointments(conv) if a["id"] == appointment_id), None)


def taken_times(conv, visit_type: str, day: date, ignore_id: str = "") -> set[str]:
    """Start times already booked on `day` for this visit type."""
    if not use_mock_api(conv):
        _real_api_missing("taken_times")
    return {
        a["time"]
        for a in _all_appointments(conv)
        if a["date"] == day.isoformat()
        and a["visit_type"] == visit_type
        and a["id"] != ignore_id
    }


def create_appointment(
    conv, owner: dict, pet: dict, visit_type: str, day: str, time: str
) -> dict:
    """Book a visit. owner: {first_name, last_name, phone}; pet: {name, species, reason}."""
    if not use_mock_api(conv):
        _real_api_missing("create_appointment")
    record = _client_for(conv, owner["first_name"], owner["last_name"], owner["phone"])
    appointment = {
        "id": f"APT-{uuid.uuid4().hex[:6].upper()}",
        "client_id": record["id"],
        "first_name": record["first_name"],
        "last_name": record["last_name"],
        "phone": record["phone"],
        "pet_name": pet["name"],
        "species": pet.get("species", ""),
        "reason": pet.get("reason", ""),
        "visit_type": visit_type,
        "date": day,
        "time": time,
    }
    changes = _changes(conv)
    changes["created"] = changes["created"] + [appointment]
    _save(conv, changes)
    return dict(appointment)


def move_appointment(conv, appointment_id: str, day: str, time: str) -> dict | None:
    if not use_mock_api(conv):
        _real_api_missing("move_appointment")
    changes = _changes(conv)
    updated = dict(changes["updated"])
    updated[appointment_id] = {
        **updated.get(appointment_id, {}),
        "date": day,
        "time": time,
    }
    changes["updated"] = updated
    _save(conv, changes)
    return get_appointment(conv, appointment_id)


def cancel_appointment(conv, appointment_id: str, reason: str = "") -> bool:
    if not use_mock_api(conv):
        _real_api_missing("cancel_appointment")
    changes = _changes(conv)
    changes["cancelled"] = changes["cancelled"] + [appointment_id]
    _save(conv, changes)
    conv.log.info("Mock cancellation", appointment_id=appointment_id, reason=reason)
    return True


# --- Messages ---------------------------------------------------------------


def save_message(conv, message: dict) -> str:
    """Leave a message for the clinic team. Returns its id."""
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
