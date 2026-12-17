"""Students, the visit calendar, enquiries, absences, messages and flags: every read and write
goes here.

Connecting the school's systems (a student information system or CRM such as PowerSchool,
Ellucian or Salesforce Education Cloud, the admissions calendar, the office inbox) means
replacing the bodies of the helpers below and nothing else.

Campus tours book through Cal.com when it is attached (functions/connectors_calendar.py): in
pre-release and live, free_starts() gives the tour times Cal.com has free and book_visit()
books a tour there, whatever USE_MOCK_API says. Both raise connectors_calendar.CalendarError on
a failure, so the caller is never told a tour is booked when it isn't. Open days, group events,
stay on the visit calendar below.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

What a call writes (visits, enquiries, absences, messages, flags) is kept in conv.state, so two
test calls never see each other's changes.

Students are looked up by the contact phone number on their record. Fixtures:
- Maya Patel, 201-555-0123 (Year 10)
- Leo Brooks, 212-555-0178 (Year 8)
- 201-555-0199: no student on file

Lenient until go-live: on the mock, any other number verifies under the student name the
caller gives (demo_student: a copy of Maya's record under that name and number), so a first
test call works with any details. The listed numbers stay strict test records for the fail
paths, and with the real system only real records verify.
"""

import re
import zlib
from datetime import date, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connectors_calendar, dates, idnv

LIVE_ENVS = connectors_calendar.LIVE_ENVS
DEFAULT_TIMEZONE = "America/New_York"  # as functions/start_function.py
NO_STUDENT_NUMBERS = ("2015550199",)
NAME_TITLES = {"mr", "mrs", "ms", "miss", "dr", "jr", "sr", "ii", "iii", "iv"}
DEMO_ID = "S-1001"


@func_description("[UTIL] School systems client, not callable directly")
def api_client(conv: Conversation):
    return "School systems client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your student information system here, or keep USE_MOCK_API on"
    )


def _students() -> list[dict]:
    def student(sid, first, last, phone, year):
        return {
            "id": sid,
            "first_name": first,
            "last_name": last,
            "phone": phone,
            "year": year,
        }

    return [
        student("S-1001", "Maya", "Patel", "2015550123", "Year 10"),
        student("S-1002", "Leo", "Brooks", "2125550178", "Year 8"),
    ]


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {
            "visits": [],
            "enquiries": [],
            "absences": [],
            "messages": [],
            "flags": [],
        }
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


def _normalise_phone(value) -> str:
    return idnv.normalize_phone(value)


# --- Students -----------------------------------------------------------------


def find_students_by_phone(conv, phone: str) -> list[dict]:
    """Every student whose record has this contact number (an empty list when there is none)."""
    if not use_mock_api(conv):
        _real_api_missing("find_students_by_phone")
    digits = _normalise_phone(phone)
    return [s for s in _students() if s["phone"] == digits]


def strict_test_number(digits: str) -> bool:
    return digits in NO_STUDENT_NUMBERS or any(
        s["phone"] == digits for s in _students()
    )


def _name_parts(name: str) -> tuple[str, str]:
    words = re.sub(r"[^\w\s'-]", " ", str(name or "")).split()
    words = [w for w in words if w.lower().strip(".") not in NAME_TITLES]
    if not words:
        return "", ""
    words = [w.capitalize() if w.islower() else w for w in words]
    if len(words) == 1:
        return "", words[0]
    return words[0], " ".join(words[1:])


def demo_student(conv, phone: str, name: str) -> dict | None:
    """On mock data, the demo record for a number that matches no student: a copy of the first
    seeded student, with the caller's number and the student name they gave. None when the
    mock is off, the number isn't a full one, or it is a strict test number."""
    digits = _normalise_phone(phone)
    if (
        not use_mock_api(conv)
        or not idnv.is_valid_phone(digits)
        or strict_test_number(digits)
    ):
        return None
    first, last = _name_parts(name)
    seed = next(s for s in _students() if s["id"] == DEMO_ID)
    return {
        **seed,
        "phone": digits,
        "first_name": first,
        "last_name": last,
        "demo": True,
    }


# --- Cal.com (campus tours) ----------------------------------------------------


def calendar_attached(conv) -> bool:
    """True when campus tours book through Cal.com on this call (pre-release or live,
    attached)."""
    return connectors_calendar.attached(conv)


def timezone(conv) -> str:
    """The school's timezone: as start_function stored it, else the `timezone` attribute."""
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
    school's time. None when Cal.com isn't used on this call (the visit calendar decides).
    Raises CalendarError."""
    if not calendar_attached(conv):
        return None
    starts = connectors_calendar.free_starts(
        conv, first, last, timezone(conv), event_type
    )
    return {s.strftime("%Y-%m-%dT%H:%M") for s in starts}


# --- Visits -------------------------------------------------------------------


def visit_slot_free(conv, slot: str) -> bool:
    """Is the tour or open-day time free? Mock: every time is free until booked on this call."""
    if not use_mock_api(conv):
        _real_api_missing("visit_slot_free")
    return all(v["slot"] != slot for v in _changes(conv)["visits"])


def book_visit(conv, visit: dict) -> str:
    """Book the visit ({"visit", "slot", "name", "phone"}, plus "email" and "event_type_id" for a
    tour with Cal.com). Returns its reference. A campus tour books through Cal.com when it is
    attached (raising CalendarError when it didn't book it); an open day never does."""
    record = {k: visit[k] for k in ("visit", "slot", "name", "phone")}
    if visit["visit"] != "tour" or not calendar_attached(conv):
        if not use_mock_api(conv):
            _real_api_missing("book_visit")
        return _record(conv, "visits", "VISIT", record)
    ref = _ref("VISIT", record)
    zone = timezone(conv)
    uid = connectors_calendar.book(
        conv,
        datetime.fromisoformat(visit["slot"]).replace(tzinfo=ZoneInfo(zone)),
        name=visit["name"],
        timezone=zone,
        phone_e164=idnv.to_e164(visit["phone"]),
        email=visit.get("email") or "",
        event_type=visit.get("event_type_id"),
        metadata={"reference": ref, "visit": "campus tour", "phone": visit["phone"]},
    )
    return _record(conv, "visits", "VISIT", {**record, "calendar_uid": uid}, ref=ref)


# --- Enquiries, absences, messages, flags ---------------------------------------


def save_enquiry(conv, enquiry: dict) -> str:
    """A course or admissions lead for the admissions team."""
    if not use_mock_api(conv):
        _real_api_missing("save_enquiry")
    return _record(conv, "enquiries", "ENQ", enquiry)


def report_absence(conv, absence: dict) -> str:
    if not use_mock_api(conv):
        _real_api_missing("report_absence")
    return _record(conv, "absences", "ABS", absence)


def save_message(conv, message: dict) -> str:
    """Leave a message for the office team."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    return _record(conv, "messages", "MSG", message)


def send_flag(conv, flag: dict) -> str:
    """Flag a safeguarding concern for the safeguarding lead."""
    if not use_mock_api(conv):
        _real_api_missing("send_flag")
    return _record(conv, "flags", "URG", flag)
