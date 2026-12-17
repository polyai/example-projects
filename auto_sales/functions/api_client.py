"""Inventory, the appointment calendar, deposit links and messages: every read and write goes
through here.

Connecting the dealership's systems (an inventory feed or dealer management system such as
VinSolutions or DealerSocket, the CRM's sales calendar and lead inbox, a payment provider that
issues deposit links) means replacing the bodies of the helpers below and nothing else; the
matching flows and their switches are listed in functions/connector_flows.py.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock is fixed, so tests and scenarios can rely on it: eight cars, one of them with a sale
pending; both appointment slots in an hour are taken when the day of the month plus the hour
divides by 5, and a slot booked on the call is taken. What a call writes (appointments, deposit
links, messages) is kept in conv.state, so two test calls never see each other's changes. There
are no fixture customers: the template never looks up a customer or an existing booking.
"""

import zlib
from datetime import datetime

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message

LIVE_ENVS = connectors_message.LIVE_ENVS
# TEMPLATE: replace with your inventory feed.
MOCK_INVENTORY = [
    {"stock": "2417", "year": 2021, "type": "suv", "desc": "midsize SUV, third row, all-wheel drive",
     "color": "gray", "miles": 38000, "price": 27900, "status": "available"},
    {"stock": "2422", "year": 2019, "type": "sedan", "desc": "compact sedan", "color": "silver",
     "miles": 52000, "price": 15400, "status": "available"},
    {"stock": "2430", "year": 2022, "type": "pickup", "desc": "crew-cab pickup, four-wheel drive",
     "color": "white", "miles": 29000, "price": 36500, "status": "available"},
    {"stock": "2433", "year": 2020, "type": "minivan", "desc": "minivan, eight seats",
     "color": "blue", "miles": 61000, "price": 21800, "status": "sale pending"},
    {"stock": "2441", "year": 2023, "type": "suv", "desc": "compact SUV", "color": "red",
     "miles": 14000, "price": 24900, "status": "available"},
    {"stock": "2445", "year": 2018, "type": "hatchback", "desc": "hatchback", "color": "black",
     "miles": 78000, "price": 11900, "status": "available"},
    {"stock": "2452", "year": 2022, "type": "sedan", "desc": "midsize hybrid sedan",
     "color": "white", "miles": 33000, "price": 22500, "status": "available"},
    {"stock": "2458", "year": 2021, "type": "minivan", "desc": "minivan, seven seats",
     "color": "silver", "miles": 44000, "price": 25900, "status": "available"},
]  # fmt: skip


@func_description("[UTIL] Dealer systems client, not callable directly")
def api_client(conv: Conversation):
    return "Dealer systems client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your dealer systems here, or keep USE_MOCK_API on"
    )


def _kept_or_sent(conv, name: str, kind: str, fields: list) -> str | None:
    return connectors_message.send_or_raise(
        conv, name, kind, fields, use_mock_api(conv), _real_api_missing
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"appointments": [], "deposit_links": [], "messages": []}
    return changes


def _record(conv, kind: str, prefix: str, record: dict) -> str:
    changes = _changes(conv)
    key = "|".join(str(v) for v in record.values())
    ref = f"{prefix}-{zlib.crc32(key.encode()) % 9000 + 1000}"
    changes[kind] = changes[kind] + [{"ref": ref, **record}]
    conv.state.mock_changes = changes
    conv.log.info(f"Mock {kind}", ref=ref)
    return ref


# --- Reads --------------------------------------------------------------------


def inventory(conv) -> list[dict]:
    """Every car on the lot, with its status ('available', 'sale pending', 'sold')."""
    if not use_mock_api(conv):
        _real_api_missing("inventory")
    return [dict(car) for car in MOCK_INVENTORY]


def slot_free(conv, slot: str) -> bool:
    """Is the appointment time ('YYYY-MM-DDTHH:MM') free? Mock: both slots in an hour are taken
    when the day of the month plus the hour divides by 5, and a time booked on this call."""
    if not use_mock_api(conv):
        _real_api_missing("slot_free")
    moment = datetime.fromisoformat(slot)
    if (moment.day + moment.hour) % 5 == 0:
        return False
    return all(a["slot"] != slot for a in _changes(conv)["appointments"])


# --- Writes -------------------------------------------------------------------


def book_appointment(conv, appointment: dict) -> str:
    """Put a test drive or trade-in appraisal on the sales calendar. Returns its reference."""
    if not use_mock_api(conv):
        _real_api_missing("book_appointment")
    return _record(conv, "appointments", "APT", appointment)


def create_deposit_link(conv, link: dict) -> dict:
    """A secure payment link for the deposit on one car: {"ref", "url"}. The text
    itself goes out through functions/sms_capability.py."""
    if not use_mock_api(conv):
        _real_api_missing("create_deposit_link")
    ref = _record(conv, "deposit_links", "DEP", link)
    return {"ref": ref, "url": f"https://pay.example.com/deposit/{ref}"}


def save_message(conv, message: dict) -> str:
    """Leave a message in the sales team's lead inbox."""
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
    return _record(conv, "messages", "MSG", message)
