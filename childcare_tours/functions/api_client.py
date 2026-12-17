"""Openings, the tour calendar, the waitlist, messages and flags: every read and write goes here.

Connecting the center's systems (childcare management software such as Brightwheel or
Procare, the director's calendar, the director's inbox) means replacing the bodies of the
helpers below and nothing else.

Tours book through Cal.com when it is attached (functions/connectors_calendar.py): in pre-release
and live, free_starts() gives the tour times Cal.com has free and book_tour() books the tour
there, whatever USE_MOCK_API says. Both raise connectors_calendar.CalendarError on a failure, so
the caller is never told a tour is booked when it isn't.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock openings are fixed, so tests and scenarios can rely on them. What a call writes
(tours, waitlist entries, messages, flags) is kept in conv.state, so two test calls never see
each other's changes. There are no fixture families: the template never looks up an enrolled
child or an existing family.
"""

import zlib
from datetime import date, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connectors_calendar, dates, idnv

LIVE_ENVS = connectors_calendar.LIVE_ENVS
DEFAULT_TIMEZONE = "America/New_York"  # as functions/start_function.py
# TEMPLATE: demo openings. True: places open; False: none; "YYYY-MM": open from that month.
MOCK_OPENINGS = {
    "infants": {"full_time": False, "part_time": False},
    "toddlers": {"full_time": "2026-11", "part_time": False},
    "preschool": {"full_time": True, "part_time": True},
    "pre_k": {"full_time": False, "part_time": False},
}


@func_description("[UTIL] Childcare system client, not callable directly")
def api_client(conv: Conversation):
    return "Childcare system client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your childcare system here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"tours": [], "waitlist": [], "messages": [], "flags": []}
    return changes


def _ref(prefix: str, record: dict) -> str:
    key = "|".join(str(v) for v in record.values())
    return f"{prefix}-{zlib.crc32(key.encode()) % 9000 + 1000}"


def _record(conv, kind: str, prefix: str, record: dict, ref: str = "") -> str:
    changes = _changes(conv)
    ref = ref or _ref(prefix, record)
    changes[kind] = changes[kind] + [{"ref": ref, **record}]
    conv.state.mock_changes = changes
    conv.log.info(f"Mock {kind}", ref=ref)
    return ref


# --- Cal.com ------------------------------------------------------------------


def calendar_attached(conv) -> bool:
    """True when tours book through Cal.com on this call (pre-release or live, attached)."""
    return connectors_calendar.attached(conv)


def timezone(conv) -> str:
    """The center's timezone: as start_function stored it, else the `timezone` attribute."""
    for value in (conv.state.timezone, dates.attr(conv, "timezone")):
        name = str(value or "").strip()
        if not name:
            continue
        try:
            ZoneInfo(name)
        except Exception:
            continue
        return name
    return DEFAULT_TIMEZONE


def event_type_choices(conv) -> list[dict]:
    """The Cal.com event types the caller must choose between ({"id", "title", "minutes"}),
    or [] when there is nothing to ask (Cal.com not used, the attribute set, or one type).
    Raises CalendarError."""
    if not calendar_attached(conv):
        return []
    return connectors_calendar.event_type_choices(conv)


def free_starts(
    conv, first: date, last: date, event_type: int | None = None
) -> set[str] | None:
    """The starts Cal.com has free from `first` to `last`, as 'YYYY-MM-DDTHH:MM' in the
    center's time. None when Cal.com isn't used on this call (the mock calendar decides).
    Raises CalendarError."""
    if not calendar_attached(conv):
        return None
    starts = connectors_calendar.free_starts(
        conv, first, last, timezone(conv), event_type
    )
    return {s.strftime("%Y-%m-%dT%H:%M") for s in starts}


# --- Reads --------------------------------------------------------------------


def place_open(conv, room: str, schedule: str, start) -> bool:
    """Is there a place in the room on that schedule from the start month?"""
    if not use_mock_api(conv):
        _real_api_missing("place_open")
    value = MOCK_OPENINGS.get(room, {}).get(schedule, False)
    if isinstance(value, str):
        y, m = value.split("-")
        return (start.year, start.month) >= (int(y), int(m))
    return bool(value)


def tour_slot_free(conv, slot: str) -> bool:
    """Is the tour time free? Mock: every time is free until booked on this call."""
    if not use_mock_api(conv):
        _real_api_missing("tour_slot_free")
    return all(t["slot"] != slot for t in _changes(conv)["tours"])


# --- Writes -------------------------------------------------------------------


def book_tour(conv, tour: dict) -> str:
    """Book the tour ({"slot", "room", "name", "phone"}, plus "email" and "event_type_id" with
    Cal.com). Returns its reference. Raises CalendarError when Cal.com didn't book it."""
    record = {k: tour[k] for k in ("slot", "room", "name", "phone")}
    if not calendar_attached(conv):
        if not use_mock_api(conv):
            _real_api_missing("book_tour")
        return _record(conv, "tours", "TOUR", record)
    ref = _ref("TOUR", record)
    zone = timezone(conv)
    uid = connectors_calendar.book(
        conv,
        datetime.fromisoformat(tour["slot"]).replace(tzinfo=ZoneInfo(zone)),
        name=tour["name"],
        timezone=zone,
        phone_e164=idnv.to_e164(tour["phone"]),
        email=tour.get("email") or "",
        event_type=tour.get("event_type_id"),
        metadata={
            "reference": ref,
            "visit": "center tour",
            "room": tour["room"],
            "phone": tour["phone"],
        },
    )
    return _record(conv, "tours", "TOUR", {**record, "calendar_uid": uid}, ref=ref)


def add_to_waitlist(conv, entry: dict) -> str:
    if not use_mock_api(conv):
        _real_api_missing("add_to_waitlist")
    return _record(conv, "waitlist", "WAIT", entry)


def save_message(conv, message: dict) -> str:
    """Leave a message for the director."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    return _record(conv, "messages", "MSG", message)


def send_flag(conv, flag: dict) -> str:
    """Flag a child-safety matter or an emergency call for the director."""
    if not use_mock_api(conv):
        _real_api_missing("send_flag")
    return _record(conv, "flags", "URG", flag)
