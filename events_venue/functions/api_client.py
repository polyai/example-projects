"""Event calendar, tour calendar, messages and alerts: every read and write goes through here.

Connecting the venue's systems (an event booking CRM such as Tripleseat or Perfect Venue, a tour
calendar, the events team's inbox, a paging or SMS service for event-day alerts) means replacing
the bodies of the helpers below and nothing else. functions/connector_flows.py lists, per flow,
what each integration has to do.

Tours book through Cal.com when it is attached (functions/connectors_calendar.py): in pre-release
and live, free_starts() gives the tour times Cal.com has free and book_tour() books the tour
there, whatever USE_MOCK_API says. Both raise connectors_calendar.CalendarError on a failure, so
the caller is never told a tour is booked when it isn't.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock calendar is a fixed pattern, so tests and scenarios can rely on it. What a call writes
(holds, tours, messages, alerts) is kept in conv.state, so two test calls never see each
other's changes. There are no fixture customers: the template never looks up an existing
booking or caller.
"""

import zlib
from datetime import date, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connectors_calendar, connectors_message, dates, idnv

LIVE_ENVS = connectors_calendar.LIVE_ENVS
DEFAULT_TIMEZONE = "America/Chicago"  # as functions/start_function.py


@func_description("[UTIL] Calendar and messaging client, not callable directly")
def api_client(conv: Conversation):
    return "Calendar client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your event calendar or messaging here, or keep USE_MOCK_API on"
    )


def _kept_or_sent(conv, name: str, kind: str, fields: list) -> str | None:
    return connectors_message.send_or_raise(
        conv, name, kind, fields, use_mock_api(conv), _real_api_missing
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"holds": [], "tours": [], "messages": [], "alerts": []}
    return changes


def _ref(prefix: str, record: dict) -> str:
    key = "|".join(str(v) for v in record.values())
    return f"{prefix}-{zlib.crc32(key.encode()) % 9000 + 1000}"


def _record(conv, kind: str, prefix: str, record: dict, ref: str = "") -> str:
    changes = _changes(conv)
    ref = ref or _ref(prefix, record)
    changes[kind] = changes[kind] + [{"ref": ref, **record}]
    conv.state.mock_changes = changes
    conv.log.info(f"Mock {kind[:-1]}", ref=ref)
    return ref


# --- Cal.com ------------------------------------------------------------------


def calendar_attached(conv) -> bool:
    """True when tours book through Cal.com on this call (pre-release or live, attached)."""
    return connectors_calendar.attached(conv)


def timezone(conv) -> str:
    """The venue's timezone: as start_function stored it, else the `timezone` attribute."""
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
) -> list[str] | None:
    """The tour starts Cal.com has free from `first` to `last`, as 'YYYY-MM-DDTHH:MM' in the
    venue's time, soonest first. None when Cal.com isn't used on this call (the mock calendar
    decides). Raises CalendarError."""
    if not calendar_attached(conv):
        return None
    starts = connectors_calendar.free_starts(
        conv, first, last, timezone(conv), event_type
    )
    return sorted({s.strftime("%Y-%m-%dT%H:%M") for s in starts})


# --- Reads --------------------------------------------------------------------


# Mock tour calendar: tours start at these times on days the events office is open.
MOCK_TOUR_TIMES = ("11:00", "14:00", "16:00")


def space_free(conv, space: str, day) -> bool:
    """Is the space free for an event that day? `space` is a key from functions/venue.py, or
    "venue" when the venue's spaces aren't configured. Mock: the whole venue, or the largest
    configured space, is taken when the date's ordinal is divisible by 4; any smaller space
    when it's divisible by 5. Held dates are taken."""
    if not use_mock_api(conv):
        _real_api_missing("space_free")
    if any(
        h["date"] == day.isoformat() and h["space"] == space
        for h in _changes(conv)["holds"]
    ):
        return False
    from functions import venue

    divisor = 4 if space == venue.largest(conv) else 5
    return day.toordinal() % divisor != 0


def tour_times(conv, day) -> tuple:
    """The tour start times the calendar has that day, as 'HH:MM'. Mock: MOCK_TOUR_TIMES."""
    if not use_mock_api(conv):
        _real_api_missing("tour_times")
    return MOCK_TOUR_TIMES


def tour_slot_free(conv, day, index: int) -> bool:
    """Is the tour time free? Mock: one start time in four is taken."""
    if not use_mock_api(conv):
        _real_api_missing("tour_slot_free")
    return (day.toordinal() + index) % 4 != 0


# --- Writes -------------------------------------------------------------------


def place_hold(conv, hold: dict) -> str:
    """Put a tentative hold on the calendar. Returns its reference."""
    if not use_mock_api(conv):
        _real_api_missing("place_hold")
    return _record(conv, "holds", "HOLD", hold)


def book_tour(conv, tour: dict) -> str:
    """Book the tour ({"slot", "name", "phone"}, plus "email" and "event_type_id" with Cal.com).
    Returns its reference. Raises CalendarError when Cal.com didn't book it."""
    if not calendar_attached(conv):
        if not use_mock_api(conv):
            _real_api_missing("book_tour")
        record = {k: tour[k] for k in ("slot", "name", "phone")}
        return _record(conv, "tours", "TOUR", record)
    record = {k: tour[k] for k in ("slot", "name", "phone")}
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
        metadata={"reference": ref, "visit": "venue tour", "phone": tour["phone"]},
    )
    return _record(conv, "tours", "TOUR", {**record, "calendar_uid": uid}, ref=ref)


def save_message(conv, message: dict) -> str:
    """Leave a message for the events team."""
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


def send_alert(conv, alert: dict) -> str:
    """Flag an event-day problem for the on-duty event manager. Posted through
    functions/connectors_message.py when delivery is on; a failed send never stops the
    emergency line, so it is logged and counted there, not raised. alert_event_manager.CONNECTED
    stays False: the caller is never told anyone was paged."""
    sent = connectors_message.deliver(
        conv,
        "urgent",
        [
            ("Situation", str(alert.get("situation") or "").replace("_", " ")),
            ("From", alert.get("name")),
            ("Number", alert.get("phone")),
            ("What's wrong", alert.get("details")),
        ],
    )
    if not sent and not use_mock_api(conv):
        _real_api_missing("send_alert")
    return _record(conv, "alerts", "URG", {**alert, "delivered": sent})
