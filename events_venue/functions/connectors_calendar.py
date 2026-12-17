"""Cal.com bookings: free slots, booking, finding a caller's bookings, rescheduling and
cancelling, through the Cal.com connector the project has attached (conv.connectors.calcom).
Every template that books through Cal.com has this file byte for byte
(scripts/check_onboarding_templates.py checks each copy against the Home Repair template's,
AGENT-071QY30D): change that one and copy it to the others.

Cal.com is used only when both hold on this call:
- the call is in pre-release or live (LIVE_ENVS). Never branch, draft or sandbox, so editing,
  starter tests, Smart QA and other test runs never book a test caller for real;
- the Cal.com connector is attached (attached()).
Otherwise the template keeps its own mock diary.

The event type: the variant attribute `calcom_event_type_id` when set; otherwise the account's
only event type that isn't hidden (event_types_list, which connections made before it was added
lack); with several, the one the caller chose from event_type_choices(), passed as
`event_type`. None found, or several and no choice, is "not configured": nothing is booked.

Every operation raises CalendarError on failure, after logging it by operation and reason only
(never Cal.com's error text, the caller's details or the booking) and counting it
(CALCOM_ERROR, "<operation>:<reason>"). The template decides what the caller hears, and never
tells them something was booked or changed when it wasn't. Each call is bounded by the connector
proxy's timeout (10 s); a timeout is a failure.

Reasons: "not_configured" (no usable event type), "missing_operation" (the connection lacks the
operation), "email_required" (the event type's booking questions require an email the caller
wasn't asked for: make email optional in Cal.com), "failed" (anything else).
"""

from datetime import UTC, date, datetime
from typing import NoReturn
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")
PROVIDER = "calcom"
EVENT_TYPE_ATTRIBUTE = "calcom_event_type_id"
EVENT_TYPES_STATE = "calcom_event_types"  # this call's visible event types
METADATA_VALUE_MAX = 500  # Cal.com's limit per metadata value
ERROR_METRIC = "CALCOM_ERROR"
DONE_METRIC = "CALCOM_DONE"
ACTIVE_STATUSES = ("accepted", "pending", "")


class CalendarError(Exception):
    """A Cal.com call that did not do what was asked. Already logged and counted."""

    def __init__(self, operation: str, reason: str):
        super().__init__(f"{operation}: {reason}")
        self.operation = operation
        self.reason = reason


@func_description(
    "[UTIL] Cal.com bookings through the attached connector, not callable directly"
)
def connectors_calendar(conv: Conversation):
    return "Cal.com bookings module."


def _connector(conv, name: str):
    try:
        connectors = conv.connectors
    except (AttributeError, NotImplementedError):
        return None
    try:
        return getattr(connectors, name, None)
    except (AttributeError, NotImplementedError):
        return None


def connector(conv):
    """The Cal.com connector this call books through, or None: Cal.com is off on this call."""
    if (getattr(conv, "env", "") or "").lower() not in LIVE_ENVS:
        return None
    return _connector(conv, PROVIDER)


def attached(conv) -> bool:
    return connector(conv) is not None


def _fail(conv, operation: str, reason: str, **safe) -> NoReturn:
    conv.log.warning("Cal.com call failed", operation=operation, reason=reason, **safe)
    conv.write_metric(ERROR_METRIC, f"{operation}:{reason}")
    raise CalendarError(operation, reason)


def _body(response):
    """A connector call answers with a requests.Response or its decoded JSON."""
    if isinstance(response, dict):
        return response, 200
    status = getattr(response, "status_code", 200)
    try:
        body = response.json()
    except Exception:
        body = None
    return (body if isinstance(body, dict) else {}), (
        status if isinstance(status, int) else 200
    )


def _email_required(body: dict) -> bool:
    """Cal.com's 400 when a booking question the caller wasn't asked is required:
    "responses - {email}error_required_field". Read here, never logged."""
    text = str(body.get("error") or body.get("message") or "").lower()
    return "email" in text and "required" in text


def _call(conv, operation: str, **kwargs) -> dict:
    """Run one connector operation and return the decoded body; raise CalendarError if it
    didn't succeed."""
    calcom = connector(conv)
    op = getattr(calcom, operation, None) if calcom is not None else None
    if not callable(op):
        _fail(conv, operation, "missing_operation")
    try:
        response = op(**kwargs)
    except Exception as error:
        _fail(conv, operation, "failed", error_type=type(error).__name__)
    body, status = _body(response)
    if status >= 300:
        _fail(
            conv,
            operation,
            "email_required" if _email_required(body) else "failed",
            status=status,
        )
    if str(body.get("status") or "success").lower() != "success":
        _fail(conv, operation, "failed", status=status)
    return body


def _has_operation(conv, operation: str) -> bool:
    calcom = connector(conv)
    return calcom is not None and callable(getattr(calcom, operation, None))


# --- The event type ----------------------------------------------------------


def _variant_value(conv, name: str) -> str:
    variant = getattr(conv, "variant", None)
    if isinstance(variant, dict):
        value = variant.get(name, "")
    else:
        value = getattr(variant, name, "") if variant else ""
    return str(value).strip() if isinstance(value, (str, int)) else ""


def _event_types(body: dict) -> list[dict]:
    """event_types_list's types: `data` is the list, or groups of them in older API versions."""
    data = body.get("data")
    if isinstance(data, dict):
        groups = data.get("eventTypeGroups") or []
        data = [
            t for g in groups if isinstance(g, dict) for t in g.get("eventTypes") or []
        ]
    return [t for t in data or [] if isinstance(t, dict)]


def configured_event_type(conv) -> int | None:
    """The variant's `calcom_event_type_id`, or None when blank. Raises CalendarError
    ("event_type", "not_configured") when it is set but isn't a number."""
    configured = _variant_value(conv, EVENT_TYPE_ATTRIBUTE)
    if not configured:
        return None
    if not configured.isdigit():
        _fail(conv, "event_type", "not_configured", source="attribute")
    return int(configured)


def _minutes(event_type: dict) -> int | None:
    value = event_type.get("lengthInMinutes", event_type.get("length"))
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def visible_event_types(conv) -> list[dict]:
    """The account's event types that aren't hidden, as {"id", "title", "minutes"}, looked up
    once per call. Raises CalendarError ("event_type", "not_configured") when the connection
    can't list them (made before event_types_list was added)."""
    cached = getattr(conv.state, EVENT_TYPES_STATE, None)
    if isinstance(cached, list):
        return cached
    if not _has_operation(conv, "event_types_list"):
        _fail(conv, "event_type", "not_configured", source="no_event_types_list")
    visible = [
        {
            "id": t["id"],
            "title": str(t.get("title") or "").strip(),
            "minutes": _minutes(t),
        }
        for t in _event_types(_call(conv, "event_types_list"))
        if t.get("hidden") is not True and isinstance(t.get("id"), int)
    ]
    setattr(conv.state, EVENT_TYPES_STATE, visible)
    return visible


def event_type_choices(conv) -> list[dict]:
    """The visible event types the caller has to choose between: every one of them when the
    attribute is blank and there are several, else [] (nothing to ask)."""
    if configured_event_type(conv) is not None:
        return []
    visible = visible_event_types(conv)
    return visible if len(visible) > 1 else []


def event_type_id(conv, chosen: int | None = None) -> int:
    """The event type to book: the variant's `calcom_event_type_id`; else `chosen` (one of
    event_type_choices, picked by the caller); else the only visible one. Raises CalendarError
    ("event_type", "not_configured") when none of those gives one."""
    configured = configured_event_type(conv)
    if configured is not None:
        return configured
    ids = [t["id"] for t in visible_event_types(conv)]
    if chosen in ids:
        return chosen
    if len(ids) != 1:
        _fail(
            conv,
            "event_type",
            "not_configured",
            visible=len(ids),
            chosen=chosen is not None,
        )
    return ids[0]


# --- Free slots --------------------------------------------------------------


def _moment(value) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def free_starts(
    conv, first: date, last: date, timezone: str, event_type: int | None = None
) -> list[datetime]:
    """Every free slot start from `first` to `last` (both included, in the business's
    timezone), soonest first, as aware datetimes in that timezone."""
    zone = ZoneInfo(timezone)
    body = _call(
        conv,
        "slots_search",
        params={
            "eventTypeId": event_type_id(conv, event_type),
            "start": first.isoformat(),
            "end": last.isoformat(),
            "timeZone": timezone,
        },
    )
    days = body.get("data")
    if not isinstance(days, dict):
        _fail(conv, "slots_search", "failed", shape="no_data")
    starts = []
    for slots in days.values():
        for slot in slots if isinstance(slots, list) else []:
            raw = slot.get("start") if isinstance(slot, dict) else slot
            moment = _moment(raw)
            if moment is not None:
                starts.append(moment.astimezone(zone))
    return sorted(starts)


# --- Bookings ----------------------------------------------------------------


def _utc(start: datetime) -> str:
    if start.tzinfo is None:
        raise ValueError("start must be timezone-aware")
    return start.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _metadata(values: dict) -> dict:
    return {
        str(k)[:40]: str(v).strip()[:METADATA_VALUE_MAX]
        for k, v in values.items()
        if v is not None and str(v).strip()
    }


def _uid(conv, operation: str, body: dict) -> str:
    data = body.get("data")
    uid = data.get("uid") if isinstance(data, dict) else None
    if not uid:
        _fail(conv, operation, "failed", shape="no_uid")
    return str(uid)


def book(
    conv,
    start: datetime,
    name: str,
    timezone: str,
    phone_e164: str = "",
    email: str = "",
    metadata: dict | None = None,
    language: str = "en",
    event_type: int | None = None,
) -> str:
    """Book the event type at `start` (aware). Returns the booking's uid."""
    attendee = {"name": name, "timeZone": timezone, "language": language}
    if phone_e164:
        attendee["phoneNumber"] = phone_e164
    if email:
        attendee["email"] = email
    body = _call(
        conv,
        "booking_create",
        json={
            "start": _utc(start),
            "eventTypeId": event_type_id(conv, event_type),
            "attendee": attendee,
            "metadata": _metadata(metadata or {}),
        },
    )
    uid = _uid(conv, "booking_create", body)
    conv.write_metric(DONE_METRIC, "booking_create")
    return uid


def reschedule(conv, uid: str, start: datetime, reason: str = "") -> str:
    """Move a booking to `start` (aware). Returns the NEW uid Cal.com gives the moved booking:
    keep it, the old one is cancelled."""
    payload = {"start": _utc(start)}
    if reason:
        payload["reschedulingReason"] = reason
    body = _call(conv, "booking_reschedule", bookingUid=uid, json=payload)
    new_uid = _uid(conv, "booking_reschedule", body)
    conv.write_metric(DONE_METRIC, "booking_reschedule")
    return new_uid


def cancel(conv, uid: str, reason: str = "") -> None:
    payload = {"cancellationReason": reason} if reason else {}
    _call(conv, "booking_cancel", bookingUid=uid, json=payload)
    conv.write_metric(DONE_METRIC, "booking_cancel")


def _digits(value) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def same_phone(a, b) -> bool:
    """The same number, whatever the formatting: equal digits, or equal national digits when
    one has the country code (+1 816... and 816..., +44 7700... and 07700...)."""
    x, y = _digits(a).lstrip("0"), _digits(b).lstrip("0")
    if len(x) < 7 or len(y) < 7:
        return False
    short, long = sorted((x, y), key=len)
    return x == y or (long.endswith(short) and len(long) - len(short) <= 3)


def find_bookings(conv, phone: str = "", name: str = "", email: str = "") -> list[dict]:
    """The caller's upcoming bookings, soonest first, each {"uid", "start" (aware), "title"}.
    Cal.com filters by email or name only, so a name or email narrows the search and the
    caller's number (attendees[].phoneNumber) picks theirs. Needs bookings_list, which older
    connections lack (CalendarError "missing_operation"): the template then hands off."""
    if not (phone or email):
        raise ValueError("find_bookings needs the caller's phone or email")
    params = {"status": "upcoming"}
    if email:
        params["attendeeEmail"] = email
    elif name:
        params["attendeeName"] = name
    body = _call(conv, "bookings_list", params=params)
    data = body.get("data")
    if isinstance(data, dict):
        data = data.get("bookings")
    now = datetime.now(UTC)
    found = []
    for booking in data if isinstance(data, list) else []:
        if not isinstance(booking, dict):
            continue
        start = _moment(booking.get("start"))
        status = str(booking.get("status") or "").lower()
        if (
            start is None
            or start < now
            or status not in ACTIVE_STATUSES
            or not booking.get("uid")
        ):
            continue
        attendees = [a for a in booking.get("attendees") or [] if isinstance(a, dict)]
        mine = any(
            (phone and same_phone(phone, a.get("phoneNumber")))
            or (email and str(a.get("email") or "").lower() == email.lower())
            for a in attendees
        )
        if mine:
            found.append(
                {
                    "uid": str(booking["uid"]),
                    "start": start,
                    "title": booking.get("title") or "",
                }
            )
    return sorted(found, key=lambda b: b["start"])
