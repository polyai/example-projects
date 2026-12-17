"""Property system client: homes to let, tours, the building roster, residents, work orders and
office messages.

Every tool reads and writes through this module, so connecting the property management system
(e.g. AppFolio, Buildium, Yardi, Entrata), a tour calendar and the office inbox means replacing
the bodies of the helpers below and nothing else (functions/connector_flows.py lists what each
flow needs). Texts go through functions/sms_capability.py, which is off until a sender is set up.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (work orders, messages, texts) in conv.state, so two test
calls never see each other's changes. The seed data is rebuilt on every read.

Fixtures (dates are relative to the day of the call). Tenants are found by phone number:
- Maria Chen, 312-555-0104, Juniper House 204: LR-20417, kitchen sink, technician booked the
  next weekday, 9am to noon
- Priya Shah, 312-555-0112, The Marlowe 3C: LR-20388, radiator, waiting for a part
- Leo Brandt, 312-555-0119, Calloway Lofts 305: LR-20431 (done yesterday) and LR-20452
  (bathroom fan, booked in four days, 1pm to 4pm)
- 201-555-0199: no tenant on file
A chat with no caller number is nobody: there is no fixture caller.

Lenient until go-live: on the mock, any other phone number finds a demo resident under the name
and apartment the caller gives (demo_tenant), and a building that isn't on the demo roster is
taken as the caller says it, so a first test call works with any details. The listed numbers
and roster buildings stay strict, for the fail paths. With the real system, only real records.

Homes and tours (mock): two studios, three one-bedrooms, two two-bedrooms and no three-bedrooms
are free for any move-in date; rents aren't in the mock (rent_range returns None), so rents
come only from the community's website. Every tour time is free until booked on the call.
"""

import hashlib
import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import idnv

LIVE_ENVS = ("pre-release", "pre_release", "live")
TICKET_PREFIX = "LR"
MOCK_AVAILABLE = {"studio": 2, "one_bedroom": 3, "two_bedroom": 2, "three_bedroom": 0}
NO_TENANT_NUMBERS = ("2015550199",)  # mock: never a record, for the fail path

# TEMPLATE: the building roster, as the property system holds it.
BUILDINGS = {
    "Juniper House": {
        "aliases": ["juniper", "calder"],
        "units": [f"{f}{n:02d}" for f in (1, 2, 3) for n in range(1, 9)],
        "range": "101 to 108, 201 to 208 and 301 to 308",
    },
    "The Marlowe": {
        "aliases": ["marlowe", "marlow", "merrow"],
        "units": [f"{f}{letter}" for f in (1, 2, 3, 4) for letter in "ABCD"],
        "range": "1A to 4D",
    },
    "Linden Court": {
        "aliases": ["linden", "wren"],
        "units": [str(n) for n in range(1, 19)],
        "range": "1 to 18",
    },
    "Calloway Lofts": {
        "aliases": ["calloway", "callaway", "galloway", "fenwick"],
        "units": [f"{f}{n:02d}" for f in (1, 2, 3) for n in range(1, 11)],
        "range": "101 to 110, 201 to 210 and 301 to 310",
    },
}


@func_description("[UTIL] Property system client, not callable directly")
def api_client(conv: Conversation):
    return "Property system client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your property system here, or keep USE_MOCK_API on"
    )


def _today(conv) -> date:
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


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {}
    changes = dict(changes)
    for kind in ("work_orders", "messages", "texts", "tours"):
        changes.setdefault(kind, [])
    return changes


# --- Roster -----------------------------------------------------------------


def match_building(conv, text) -> str:
    """The roster name for what the caller said ("the marlowe", "calder"), or ""."""
    if not use_mock_api(conv):
        _real_api_missing("match_building")
    t = str(text or "").lower()
    for name, b in BUILDINGS.items():
        if name.lower().replace("the ", "") in t or any(a in t for a in b["aliases"]):
            return name
    # Lenient on the mock: a building that isn't on the demo roster is taken as said.
    said = " ".join(str(text or "").split()).strip(" .,")
    if said.lower() in ("", "none", "unknown", "not given", "n/a"):
        return ""
    return " ".join(w if w[:1].isupper() else w.capitalize() for w in said.split())


def has_unit(conv, building: str, unit: str) -> bool:
    """Is the apartment in the building? On the mock, any apartment of a building that isn't
    on the demo roster (lenient)."""
    if not use_mock_api(conv):
        _real_api_missing("has_unit")
    if building not in BUILDINGS:
        return bool(unit)
    return unit in BUILDINGS[building]["units"]


def on_roster(conv, building: str) -> bool:
    return building in BUILDINGS


def unit_range(conv, building: str) -> str:
    return BUILDINGS.get(building, {}).get("range", "")


def building_names(conv) -> list[str]:
    return list(BUILDINGS)


# --- Tenants and tickets ----------------------------------------------------


def _tenants(conv) -> list[dict]:
    t = _today(conv)
    return [
        {
            "id": "T-001",
            "first_name": "Maria",
            "last_name": "Chen",
            "phone": "3125550104",
            "building": "Juniper House",
            "unit": "204",
            "tickets": [
                {
                    "ticket": "LR-20417",
                    "issue": "the kitchen sink leaking under the cabinet",
                    "status": "booked",
                    "opened": t - timedelta(days=5),
                    "visit_day": _weekdays_ahead(t, 1),
                    "visit_window": "9am to noon",
                    "note": "permission to enter was given",
                }
            ],
        },
        {
            "id": "T-002",
            "first_name": "Priya",
            "last_name": "Shah",
            "phone": "3125550112",
            "building": "The Marlowe",
            "unit": "3C",
            "tickets": [
                {
                    "ticket": "LR-20388",
                    "issue": "the radiator banging",
                    "status": "waiting_for_part",
                    "opened": t - timedelta(days=9),
                    "part_due": t + timedelta(days=6),
                    "note": "the visit is booked once the part arrives",
                }
            ],
        },
        {
            "id": "T-003",
            "first_name": "Leo",
            "last_name": "Brandt",
            "phone": "3125550119",
            "building": "Calloway Lofts",
            "unit": "305",
            "tickets": [
                {
                    "ticket": "LR-20431",
                    "issue": "the dishwasher not draining",
                    "status": "completed",
                    "opened": t - timedelta(days=2),
                    "done_day": t - timedelta(days=1),
                    "note": "the drain line was cleared",
                },
                {
                    "ticket": "LR-20452",
                    "issue": "the bathroom fan making a noise",
                    "status": "booked",
                    "opened": t - timedelta(days=3),
                    "visit_day": t + timedelta(days=4),
                    "visit_window": "1pm to 4pm",
                    "note": "you'd like to be home for it",
                },
            ],
        },
    ]


def find_tenants_by_phone(conv, phone: str) -> list[dict]:
    """Tenants whose phone on file is this number (read_phone's form). idnv's lookup."""
    if not use_mock_api(conv):
        _real_api_missing("find_tenants_by_phone")
    digits = idnv.normalize_phone(phone)
    return [t for t in _tenants(conv) if t["phone"] == digits]


def unit_key(unit) -> str:
    """'Apartment 3C', 'apt #3c' and '3 C' all give '3C'."""
    t = re.sub(
        r"^\s*(?:apartment|apt\.?|unit|number|no\.?|suite)\s*",
        "",
        str(unit or ""),
        flags=re.IGNORECASE,
    )
    return re.sub(r"[^0-9A-Za-z]", "", t).upper()


def demo_tenant(
    conv, phone: str, name: str, building: str = "", unit: str = ""
) -> dict | None:
    """Mock only: the demo resident for a number with no tenant on file, under the name and
    apartment the caller gives, so a test call verifies with any details. It has one open work
    order. With no name yet it has none (idnv then asks for it). None with the real system or for
    a listed number."""
    if not use_mock_api(conv):
        return None
    digits = idnv.normalize_phone(phone)
    if digits in NO_TENANT_NUMBERS or any(t["phone"] == digits for t in _tenants(conv)):
        return None
    words = re.findall(r"[A-Za-z'-]+", str(name or ""))
    t = _today(conv)
    return {
        "id": "T-DEMO",
        "first_name": words[0].capitalize() if len(words) > 1 else "",
        "last_name": words[-1].capitalize() if words else "",
        "phone": digits,
        "building": building,
        "unit": unit_key(unit),
        "demo": True,
        "tickets": [
            {
                "ticket": "LR-20500",
                "issue": "the bathroom tap dripping",
                "status": "booked",
                "opened": t - timedelta(days=2),
                "visit_day": _weekdays_ahead(t, 2),
                "visit_window": "9am to noon",
                "note": "permission to enter was given",
            }
        ],
    }


def tickets_for(conv, tenant: dict) -> list[dict]:
    """The tenant's work orders, newest last."""
    if not use_mock_api(conv):
        _real_api_missing("tickets_for")
    if (tenant or {}).get("demo"):
        return list(tenant.get("tickets") or [])
    for t in _tenants(conv):
        if t["id"] == (tenant or {}).get("id"):
            return list(t["tickets"])
    return []


# --- Homes and tours --------------------------------------------------------


def available_homes(conv, floor_plan: str, move_in) -> int:
    """How many homes of the floor plan are free for the move-in date (None: any date)."""
    if not use_mock_api(conv):
        _real_api_missing("available_homes")
    return MOCK_AVAILABLE.get(floor_plan, 0)


def rent_range(conv, floor_plan: str) -> tuple[int, int] | None:
    """The floor plan's monthly rent range in dollars, from the property system. The mock has
    none: rents are never made up, so the agent answers them from the website only."""
    if not use_mock_api(conv):
        _real_api_missing("rent_range")
    return None


def tour_slot_free(conv, slot: str) -> bool:
    """Is the tour time ('YYYY-MM-DDTHH:MM') free? Mock: free unless booked on this call."""
    if not use_mock_api(conv):
        _real_api_missing("tour_slot_free")
    return all(t["slot"] != slot for t in _changes(conv)["tours"])


def book_tour(conv, tour: dict) -> str:
    """Put a tour on the calendar. Returns its reference."""
    if not use_mock_api(conv):
        _real_api_missing("book_tour")
    changes = _changes(conv)
    ref = f"TOUR-{1001 + len(changes['tours'])}"
    changes["tours"] = changes["tours"] + [{"ref": ref, **tour}]
    conv.state.mock_changes = changes
    conv.log.info("Mock tour", ref=ref)
    return ref


# --- Writes -----------------------------------------------------------------


def create_work_order(conv, order: dict) -> str:
    """Open a work order. Returns its ticket number ("LR-30418").
    TEMPLATE: create the work order in your property system here."""
    if not use_mock_api(conv):
        _real_api_missing("create_work_order")
    changes = _changes(conv)
    seed = f"{order.get('building')}|{order.get('unit')}|{order.get('category')}|{len(changes['work_orders'])}"
    ticket = f"{TICKET_PREFIX}-{30000 + int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) % 10000}"
    changes["work_orders"] = changes["work_orders"] + [{"ticket": ticket, **order}]
    conv.state.mock_changes = changes
    conv.log.info("Mock work order", ticket=ticket, priority=order.get("priority"))
    return ticket


def update_work_order(conv, ticket: str, changes_to_make: dict) -> str:
    """Change details on a work order opened on this call. TEMPLATE: your property system."""
    if not use_mock_api(conv):
        _real_api_missing("update_work_order")
    changes = _changes(conv)
    changes["work_orders"] = [
        {**o, **changes_to_make} if o.get("ticket") == ticket else o
        for o in changes["work_orders"]
    ]
    conv.state.mock_changes = changes
    conv.log.info("Mock work order update", ticket=ticket)
    return ticket


def save_message(conv, message: dict) -> str:
    """Leave a message for the office. Returns its id. TEMPLATE: your office inbox or CRM."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock message", topic=message.get("topic"))
    return record["id"]
