"""Calendar, bookings, checklist emails and messages for the firm.

Every tool reads and writes through this module, so connecting the firm's calendar and client
CRM (Microsoft 365, Calendly, TaxDome or Karbon, for example), its email sender and the practice
inbox means replacing the bodies of the helpers below and nothing else.

Meetings book through Cal.com when it is attached (functions/connectors_calendar.py): in
pre-release and live, free_starts() says which meeting times Cal.com has free and
create_appointment() books (or moves) the Cal.com booking, whatever USE_MOCK_API says. Both raise
connectors_calendar.CalendarError on a failure, so the caller is never told a meeting is booked
when it isn't.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (appointments, checklist emails, messages) in conv.state, so
two test calls never see each other's changes. There are no fixture clients: the template never
looks up an existing client, return or invoice.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connectors_calendar, dates, idnv

LIVE_ENVS = connectors_calendar.LIVE_ENVS
DEFAULT_TIMEZONE = "America/New_York"  # as functions/start_function.py


@func_description("[UTIL] Calendar and inbox client, not callable directly")
def api_client(conv: Conversation):
    return "Calendar and inbox client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your calendar, email or inbox here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"appointments": [], "cancelled": [], "emails": [], "messages": []}
    return dict(changes)


def calendar_attached(conv) -> bool:
    """True when meetings book through Cal.com on this call (pre-release or live, attached)."""
    return connectors_calendar.attached(conv)


def timezone(conv) -> str:
    """The firm's timezone: as start_function stored it, else the `timezone` attribute."""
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
) -> set[tuple[str, str]] | None:
    """The times Cal.com has free from `first` to `last`, as (YYYY-MM-DD, HH:MM) in the firm's
    time. None when Cal.com isn't used on this call (the mock calendar decides). Raises
    CalendarError."""
    if not calendar_attached(conv):
        return None
    starts = connectors_calendar.free_starts(
        conv, first, last, timezone(conv), event_type
    )
    return {(s.date().isoformat(), s.strftime("%H:%M")) for s in starts}


def slot_taken(conv, day: date, index: int) -> bool:
    """Whether the day's index-th meeting time is already taken. The mock calendar is
    deterministic (a slot is taken when (day.toordinal() + index) % 3 == 0) plus anything
    booked on this call. TEMPLATE: the preparers' calendars."""
    if not use_mock_api(conv):
        _real_api_missing("slot_taken")
    booked = {(a["date"], a["index"]) for a in _changes(conv)["appointments"]}
    return (day.toordinal() + index) % 3 == 0 or (day.isoformat(), index) in booked


def _calendar_booking(conv, appointment: dict, ref: str, replaces_uid: str) -> str:
    """Book (or move) the meeting in Cal.com. Returns the booking's uid."""
    start = datetime.fromisoformat(appointment["slot"]).replace(
        tzinfo=ZoneInfo(timezone(conv))
    )
    if replaces_uid:
        return connectors_calendar.reschedule(
            conv, replaces_uid, start, "Changed by the caller on a phone call"
        )
    return connectors_calendar.book(
        conv,
        start,
        name=appointment["name"],
        timezone=timezone(conv),
        phone_e164=idnv.to_e164(appointment["phone"]),
        email=appointment.get("email") or "",
        event_type=appointment.get("event_type_id"),
        metadata={
            "reference": ref,
            "service": appointment["service"],
            "client_status": appointment["client_status"],
            "meeting": appointment["format"],
            "phone": appointment["phone"],
        },
    )


def create_appointment(conv, appointment: dict, replaces: dict | None = None) -> dict:
    """Book a meeting with the caller's details. Returns {"ref": its reference,
    "calendar_uid": the Cal.com booking's uid, or "" when Cal.com isn't used}. `replaces` is
    an earlier booking on this call ({"date", "index", "ref", "calendar_uid"}) that this one
    replaces, which frees its slot; in Cal.com it is moved, not booked twice. Raises
    CalendarError when Cal.com didn't book it. TEMPLATE: book it in the calendar and create
    the client record."""
    replaces = replaces or {}
    changes = _changes(conv)
    ref = f"AP-{len(changes['appointments']) + len(changes['cancelled']) + 1}"
    uid = ""
    if calendar_attached(conv):
        moved_uid = replaces.get("calendar_uid") or ""
        if moved_uid and replaces.get("ref"):
            # Cal.com's reschedule keeps the booking's metadata, reference included.
            ref = replaces["ref"]
        uid = _calendar_booking(conv, appointment, ref, moved_uid)
    elif not use_mock_api(conv):
        _real_api_missing("create_appointment")
    appointments = changes["appointments"]
    if replaces:
        key = (replaces["date"], replaces["index"])
        changes["cancelled"] = changes["cancelled"] + [
            a for a in appointments if (a["date"], a["index"]) == key
        ]
        appointments = [a for a in appointments if (a["date"], a["index"]) != key]
    changes["appointments"] = appointments + [
        {"ref": ref, **appointment, "calendar_uid": uid}
    ]
    conv.state.mock_changes = changes
    conv.log.info(
        "Calendar appointment" if uid else "Mock appointment",
        ref=ref,
        service=appointment.get("service"),
    )
    return {"ref": ref, "calendar_uid": uid}


def send_checklist(conv, email: str, checklist: str, body: str) -> None:
    """Email the caller a document checklist. TEMPLATE: the firm's email sender or portal."""
    if not use_mock_api(conv):
        _real_api_missing("send_checklist")
    changes = _changes(conv)
    changes["emails"] = changes["emails"] + [
        {"email": email, "checklist": checklist, "body": body}
    ]
    conv.state.mock_changes = changes
    conv.log.info("Mock checklist email", checklist=checklist)


def save_message(conv, message: dict) -> str:
    """Leave a message for someone at the firm. Returns its reference. TEMPLATE: the practice
    inbox (Karbon, TaxDome or email)."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"ref": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info(
        "Mock message", recipient=message.get("recipient"), urgent=message.get("urgent")
    )
    return record["ref"]
