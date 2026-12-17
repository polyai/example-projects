"""Dispatch, paging and messaging client: visit bookings, urgent flags and office messages.

Every tool writes through this module, so connecting the dispatch system (ServiceTitan,
Housecall Pro, Jobber), an on-call pager and the office inbox means replacing the bodies of the
helpers below and nothing else.

Visits book through Cal.com when it is attached (functions/connectors_calendar.py): in
pre-release and live, free_window_starts() says which arrival windows Cal.com has free and
create_booking() books (or moves) the Cal.com booking, whatever USE_MOCK_API says. Both raise
connectors_calendar.CalendarError on a failure, so the caller is never told a visit is booked
when it isn't.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (bookings, urgent flags, messages) in conv.state, so two
test calls never see each other's changes. There are no fixture customers: the template never
looks up an existing customer or booking.
"""

import hashlib
from datetime import date, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connectors_calendar, idnv

LIVE_ENVS = connectors_calendar.LIVE_ENVS
REFERENCE_PREFIX = "HR"
DEFAULT_TIMEZONE = "America/Chicago"  # as functions/start_function.py


@func_description("[UTIL] Dispatch and messaging client, not callable directly")
def api_client(conv: Conversation):
    return "Dispatch client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your dispatch system or messaging here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"bookings": [], "cancelled": [], "urgent": [], "messages": []}
    return dict(changes)


def calendar_attached(conv) -> bool:
    """True when visits book through Cal.com on this call (pre-release or live, attached)."""
    return connectors_calendar.attached(conv)


def timezone(conv) -> str:
    """The business's timezone, as start_function stored it."""
    name = str(conv.state.timezone or "").strip()
    try:
        ZoneInfo(name)
    except Exception:
        return DEFAULT_TIMEZONE
    return name


def event_type_choices(conv) -> list[dict]:
    """The Cal.com event types the caller must choose between ({"id", "title", "minutes"}),
    or [] when there is nothing to ask (Cal.com not used, the attribute set, or one type).
    Raises CalendarError."""
    if not calendar_attached(conv):
        return []
    return connectors_calendar.event_type_choices(conv)


def free_window_starts(
    conv, first: date, last: date, event_type: int | None = None
) -> set[tuple[str, int]] | None:
    """The window starts Cal.com has free from `first` to `last`, as (YYYY-MM-DD, hour) in the
    business's time; a window is free when a slot starts exactly on the hour. None when Cal.com
    isn't used on this call (every mock window is open). Raises CalendarError."""
    if not calendar_attached(conv):
        return None
    starts = connectors_calendar.free_starts(
        conv, first, last, timezone(conv), event_type
    )
    return {(s.date().isoformat(), s.hour) for s in starts if s.minute == 0}


def _calendar_booking(conv, booking: dict, ref: str, replaces_uid: str) -> str:
    """Book (or move) the visit in Cal.com. Returns the booking's uid."""
    zone = ZoneInfo(timezone(conv))
    start = datetime.fromisoformat(f"{booking['date']}T{booking['start']}").replace(
        tzinfo=zone
    )
    if replaces_uid:
        return connectors_calendar.reschedule(
            conv, replaces_uid, start, "Changed by the caller on a phone call"
        )
    return connectors_calendar.book(
        conv,
        start,
        name=booking["name"],
        timezone=timezone(conv),
        phone_e164=idnv.to_e164(booking["phone"]),
        email=booking.get("email") or "",
        event_type=booking.get("event_type_id"),
        metadata={
            "reference": ref,
            "visit": booking["type"],
            "trade": booking["trade"],
            "urgency": booking["urgency"],
            "problem": booking["problem"],
            "address": booking["address"],
            "zip": booking["zip"],
            "phone": booking["phone"],
        },
    )


def create_booking(conv, booking: dict, replaces: dict | None = None) -> dict:
    """Book an arrival window. Returns {"ref": the reference callers are given ("HR-1234"),
    "calendar_uid": the Cal.com booking's uid, or "" when Cal.com isn't used}. `replaces` is
    an earlier booking on this call ({"ref", "calendar_uid"}) that the new one replaces: in
    Cal.com it is moved, not booked twice. Raises CalendarError when Cal.com didn't book it."""
    replaces = replaces or {}
    seed = f"{booking['name']}|{booking['date']}|{booking['start']}".encode()
    ref = f"{REFERENCE_PREFIX}-{int(hashlib.md5(seed).hexdigest(), 16) % 10000:04d}"
    uid = ""
    if calendar_attached(conv):
        moved_uid = replaces.get("calendar_uid") or ""
        if moved_uid and replaces.get("ref"):
            # Cal.com's reschedule keeps the booking's metadata, reference included.
            ref = replaces["ref"]
        uid = _calendar_booking(conv, booking, ref, moved_uid)
    elif not use_mock_api(conv):
        _real_api_missing("create_booking")
    changes = _changes(conv)
    kept = [b for b in changes["bookings"] if b.get("ref") != ref]
    changes["bookings"] = kept + [{"ref": ref, **booking, "calendar_uid": uid}]
    if replaces.get("ref") and replaces["ref"] != ref:
        changes["cancelled"] = changes["cancelled"] + [replaces["ref"]]
    conv.state.mock_changes = changes
    conv.log.info(
        "Calendar booking" if uid else "Mock booking",
        ref=ref,
        date=booking["date"],
        start=booking["start"],
    )
    return {"ref": ref, "calendar_uid": uid}


def flag_urgent(conv, report: dict) -> str:
    """Flag an urgent report (gas smell, CO alarm, no heat or no cooling with someone at
    risk) for the team. Returns its id. TEMPLATE: page the on-call technician here."""
    if not use_mock_api(conv):
        _real_api_missing("flag_urgent")
    changes = _changes(conv)
    record = {"id": f"URG-{len(changes['urgent']) + 1}", **report}
    changes["urgent"] = changes["urgent"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock urgent flag", kind=report.get("kind"))
    return record["id"]


def save_message(conv, message: dict) -> str:
    """Leave a message for the office. Returns its id."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock message", topic=message.get("topic"))
    return record["id"]
