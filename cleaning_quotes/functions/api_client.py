"""Booking, alert and messaging client: clean bookings, urgent flags and office messages.

Every tool writes through this module, so connecting the booking system (Jobber, for example),
the owner's urgent-alert texts and the office inbox means replacing the bodies of the helpers
below and nothing else. The booking system sends the secure link for the card and any access
code; this template never takes either by phone.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (bookings, urgent flags, messages) in conv.state, so two
test calls never see each other's changes. There are no fixture customers: the template never
looks up an existing customer or booking.
"""

import hashlib

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")
REFERENCE_PREFIX = "CL"


@func_description("[UTIL] Booking and messaging client, not callable directly")
def api_client(conv: Conversation):
    return "Booking client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your booking system or messaging here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"bookings": [], "cancelled": [], "urgent": [], "messages": []}
    return dict(changes)


def create_booking(conv, booking: dict, replaces: str = "") -> str:
    """Book a crew arrival window. Returns the reference callers are given ("CL-1234").
    `replaces` is an earlier booking on this call that the new one replaces. TEMPLATE: the
    booking system texts the caller the secure link for the card and any access code."""
    if not use_mock_api(conv):
        _real_api_missing("create_booking")
    seed = f"{booking['name']}|{booking['date']}|{booking['start']}".encode()
    ref = f"{REFERENCE_PREFIX}-{int(hashlib.md5(seed).hexdigest(), 16) % 10000:04d}"
    changes = _changes(conv)
    changes["bookings"] = changes["bookings"] + [{"ref": ref, **booking}]
    if replaces and replaces != ref:
        changes["cancelled"] = changes["cancelled"] + [replaces]
    conv.state.mock_changes = changes
    conv.log.info("Mock booking", ref=ref, date=booking["date"], start=booking["start"])
    return ref


def flag_urgent(conv, report: dict) -> str:
    """Flag an urgent report (a cleaning product exposure, an injury, damage, something
    missing, a crew that hasn't arrived) for the team. Returns its id. TEMPLATE: text the
    owner's urgent-alert mobile here, and set safety.ALERTS_CONNECTED to True."""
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
