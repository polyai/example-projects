"""Listings, appointments, urgent flags and office messages.

Every tool reads and writes through this module, so connecting the listings feed (an MLS or
IDX provider), the agents' calendars and CRM (Follow Up Boss, for example), the managing
broker's urgent alerts and the office inbox means replacing the bodies of the helpers below
and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (appointments, urgent flags, messages) in conv.state, so two
test calls never see each other's changes. There are no fixture customers: the template never
looks up an existing client or their deal. Listings are public facts only.
"""

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")

# Mock listings feed. TEMPLATE: your MLS or IDX feed. notice_hours is the notice a showing
# needs; status is "active" or "under_contract".
MOCK_LISTINGS = [
    {"id": "GR-2041", "street": "2417 Tamsen Street", "city": "Denver", "beds": 3, "baths": 2,
     "home": "3 bed, 2 bath", "list_price": 649000, "notice_hours": 2, "status": "active"},
    {"id": "GR-2056", "street": "815 Wexley Avenue", "city": "Lakewood", "beds": 4, "baths": 3,
     "home": "4 bed, 3 bath", "list_price": 785000, "notice_hours": 24, "status": "active"},
    {"id": "GR-2063", "street": "3302 Orrin Court", "city": "Aurora", "beds": 2, "baths": 1,
     "home": "2 bed condo", "list_price": 389000, "notice_hours": 24, "status": "active"},
    {"id": "GR-2070", "street": "1290 Bellcroft Drive", "city": "Englewood", "beds": 3, "baths": 2,
     "home": "3 bed, 2 bath", "list_price": 559000, "notice_hours": None, "status": "under_contract"},
    {"id": "GR-2078", "street": "4471 Hadley Pine Way", "city": "Arvada", "beds": 5, "baths": 4,
     "home": "5 bed, 4 bath", "list_price": 1150000, "notice_hours": 2, "status": "active"},
    {"id": "GR-2085", "street": "960 Pellston Street", "city": "Denver", "beds": 2, "baths": 1,
     "home": "2 bed, 1 bath", "list_price": 475000, "notice_hours": 24, "status": "active"},
]  # fmt: skip


@func_description("[UTIL] Listings and appointments client, not callable directly")
def api_client(conv: Conversation):
    return "Listings and appointments client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your listings feed, calendar or CRM here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"appointments": [], "cancelled": [], "urgent": [], "messages": []}
    return dict(changes)


def listings(conv) -> list[dict]:
    """Every listing the brokerage has, active or under contract. TEMPLATE: your MLS or IDX
    feed (the brokerage's own listings only)."""
    if not use_mock_api(conv):
        _real_api_missing("listings")
    return [dict(x) for x in MOCK_LISTINGS]


def booked_slots(conv) -> set[str]:
    """Slots already taken, as "YYYY-MM-DD HH:MM". TEMPLATE: the agents' calendars."""
    if not use_mock_api(conv):
        _real_api_missing("booked_slots")
    return {f"{a['date']} {a['start']}" for a in _changes(conv)["appointments"]}


def create_appointment(conv, appointment: dict, replaces: dict | None = None) -> str:
    """Book a showing, a buyer call or a valuation visit with the lead's details. Returns its
    id. `replaces` is an earlier appointment on this call that the new one replaces, which
    frees its slot. TEMPLATE: book it in the agents' calendar and create the lead in the CRM."""
    if not use_mock_api(conv):
        _real_api_missing("create_appointment")
    changes = _changes(conv)
    record = {"id": f"AP-{len(changes['appointments']) + 1}", **appointment}
    appointments = changes["appointments"]
    if replaces:
        key = (replaces["date"], replaces["start"])
        changes["cancelled"] = changes["cancelled"] + [
            a for a in appointments if (a["date"], a["start"]) == key
        ]
        appointments = [a for a in appointments if (a["date"], a["start"]) != key]
    changes["appointments"] = appointments + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock appointment", id=record["id"], kind=appointment.get("kind"))
    return record["id"]


def add_lead_note(conv, appointment_id: str, note: str) -> None:
    """Add a detail the caller gave after booking to the lead. TEMPLATE: a CRM note."""
    if not use_mock_api(conv):
        _real_api_missing("add_lead_note")
    changes = _changes(conv)
    changes["appointments"] = [
        {**a, "notes": (a.get("notes", "") + "; " + note).strip("; ")}
        if a["id"] == appointment_id
        else a
        for a in changes["appointments"]
    ]
    conv.state.mock_changes = changes


def flag_urgent(conv, report: dict) -> str:
    """Flag an urgent report (wire fraud, money already wired, danger at a home) for the
    managing broker. Returns its id. TEMPLATE: alert the broker here, and set
    safety.ALERTS_CONNECTED to True."""
    if not use_mock_api(conv):
        _real_api_missing("flag_urgent")
    changes = _changes(conv)
    record = {"id": f"URG-{len(changes['urgent']) + 1}", **report}
    changes["urgent"] = changes["urgent"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock urgent flag", kind=report.get("kind"))
    return record["id"]


def save_message(conv, message: dict) -> str:
    """Leave a message for the office. Returns its id. TEMPLATE: the office inbox or CRM."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock message", topic=message.get("topic"))
    return record["id"]
