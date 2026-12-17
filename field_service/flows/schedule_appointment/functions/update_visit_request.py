from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, idnv, policy, visits

READBACK_KEY = "booking"
LOOKUP_KEY = "booking"

ASK_PROBLEM = visits.ASK_PROBLEM
ASK_WHERE = "And is that inside the house or outside?"
ASK_WHEN_REPAIR = "Would you like the earliest we've got, or is there a particular day that suits you?"
ASK_WHEN_ROUTINE = "What day would suit you?"
ROUTINE_TYPES = ("Maintenance Check", "Deep Clean")


def visit_request(conv) -> dict:
    req = conv.state.visit_request
    if not isinstance(req, dict):
        req = {
            "issue": "",
            "service_type": "",
            "location": "",
            "indoor": None,
            "notes": "",
        }
    return dict(req)


def issue_phrase(issue: str) -> str:
    """The problem as it follows "for" in the readback, as the model passed it."""
    return " ".join(str(issue or "").split()).rstrip(".")


def missing_detail(req: dict) -> str:
    """The next thing to ask for, in the design's words, or "" when the request is complete."""
    if not req["issue"]:
        return ASK_PROBLEM
    if req["indoor"] is None:
        return ASK_WHERE
    return ""


def when_question(req: dict) -> str:
    return ASK_WHEN_ROUTINE if req["service_type"] in ROUTINE_TYPES else ASK_WHEN_REPAIR


def booking_fields(conv, req: dict, window: dict | None) -> list[tuple[str, str]]:
    """What the caller says yes to: the problem in their words, the day, the window and the
    address on the account (never read out)."""
    now = visits.words_now(conv)
    return [
        ("problem", issue_phrase(req["issue"])),
        ("day", visits.on_day(window["date"], now) if window else ""),
        ("window", visits.between(window) if window else ""),
        ("address", "at the address on your account"),
        ("place", (req.get("location") or "").strip()),  # said only when it's corrected
    ]


def booking_readback(conv, req: dict, window: dict, only: dict | None = None) -> str:
    """The readback sentence and the question. `only` holds the changed fields after a
    correction: then only those are said (with the day, when the window changed)."""
    f = dict(booking_fields(conv, req, window))
    if only is None:
        return (
            f"So that's for {f['problem']} {f['day']}, arriving {f['window']}, {f['address']}. "
            "Shall I book that?"
        )

    parts = []
    if "problem" in only:
        parts.append(f["problem"])
    elif "place" in only:
        parts.append(f"in {f['place']}")
    if "day" in only or "window" in only:
        parts.append(f"arriving {f['window']} {f['day']}")
    return f"So that's {', '.join(parts)}. Shall I book that?"


def first_readback(conv, req: dict, window: dict) -> str:
    """The first readback: the whole visit, day and window included."""
    return booking_readback(conv, req, window)


def request_state(conv) -> str:
    req = visit_request(conv)
    windows = visits.looked_up(conv, LOOKUP_KEY)
    lines = [
        "Task: book a new visit",
        "Problem: " + (req["issue"] or "not given"),
        "Service type: " + (req["service_type"] or "General Service (default)"),
        "Inside or outside: "
        + (
            "not known"
            if req["indoor"] is None
            else ("inside" if req["indoor"] else "outside")
        ),
        f"Windows looked up: {len(windows)}"
        if windows
        else "Windows looked up: none yet",
    ]
    declined = policy.services_not_offered(conv)
    if declined:
        lines.append(
            "Jobs we don't do: "
            + "; ".join(declined)
            + ". If the problem is one of these, book "
            "nothing: say we don't do that (\"We don't do roofing, I'm afraid.\") and offer to put "
            "them through to the team (hand the call off)."
        )
    missing = missing_detail(req)
    if missing:
        nxt = f'Ask: "{missing}"'
    elif not windows:
        nxt = (
            "Ask when suits them, unless they've said: for a repair or estimate, "
            f'"{ASK_WHEN_REPAIR}"; for routine maintenance or a clean, "{ASK_WHEN_ROUTINE}" '
            "Then call find_visit_time with their answer."
        )
    else:
        nxt = "Offer windows from the latest find_visit_time response, then call make_new_appointment with the one they choose."
    return visits.call_state(conv, lines, nxt)


OUTSIDE_AREA = (
    "NOT BOOKED: the address on the account is outside the area we cover. Say: \"I'm sorry, "
    "your address is outside the area we cover. Would you like me to put you through to the "
    'team?" If they would, hand the call off.'
)


def in_area(conv, customer: dict | None) -> bool:
    """Whether the account's ZIP is in policy_service_area. Only ZIP codes and ZIP prefixes
    (digits) are checked against the account; town names are for callers who ask. A blank
    area, a list with no ZIPs, or an account with no ZIP: not checked."""
    zips = [x.replace(" ", "") for x in policy.service_area(conv)]
    zips = [x for x in zips if x.isdigit()]
    account_zip = str((customer or {}).get("zip") or "").strip()[:5]
    if not zips or not account_zip:
        return True
    return any(account_zip.startswith(z) for z in zips)


def check_open(conv):
    """The refusal every booking tool shares, or None when the request can be updated."""
    if not idnv.is_verified(conv):
        return connector_flows.gate(conv, "schedule_appointment")
    if not in_area(conv, idnv.customer(conv)):
        return OUTSIDE_AREA
    if conv.state.booked_appointment_id:
        return (
            "ALREADY BOOKED - do not book it again. If the caller wants to change it, call "
            "start_reschedule_appointment; for another visit, handle_service_request."
        )
    return None


@func_description(
    "Save/update caller’s problem, service, inside/outside and technician notes whenever supplied/changed."
)
@func_parameter(
    "issue",
    'The problem as it follows "for" in the readback, in your voice, keeping their details: "the leak under your sink", "your AC tune-up"; never a verb phrase.',
)
@func_parameter(
    "service_type",
    "General Service=repair/unsure; Maintenance Check=tune-up/routine; Deep Clean; Emergency Repair. Unspecified problem=blank.",
)
@func_parameter(
    "location",
    "Where the problem is, as it follows 'in': 'the upstairs bathroom'. Blank if not said.",
)
@func_parameter(
    "indoor_or_outdoor",
    "indoor or outdoor if they said or it's obvious (a sink is indoor, gutters outdoor); otherwise blank.",
)
@func_parameter(
    "notes", "Notes the caller wants the technician to have; blank if none."
)
def update_visit_request(
    conv: Conversation,
    flow: Flow,
    issue: str,
    service_type: str,
    location: str,
    indoor_or_outdoor: str,
    notes: str,
):
    refusal = check_open(conv)
    if refusal:
        return refusal

    catalog = api_client.service_types(conv)
    wanted_type = str(service_type or "").strip().lower()
    chosen = next((s for s in catalog if s.lower() == wanted_type), "")
    if wanted_type and not chosen:
        return (
            f"NOT SAVED: service_type {service_type!r} must be one of "
            + ", ".join(f"'{s}'" for s in catalog)
            + f", or blank. Call again with one of them.\n\n{request_state(conv)}"
        )
    side = str(indoor_or_outdoor or "").strip().lower()
    if side not in ("", "indoor", "outdoor"):
        return (
            f"NOT SAVED: indoor_or_outdoor {indoor_or_outdoor!r} must be 'indoor', 'outdoor' or "
            f"blank. Call again with one of them.\n\n{request_state(conv)}"
        )
    req = visit_request(conv)
    if str(issue or "").strip():
        req["issue"] = issue.strip()
    if chosen:
        req["service_type"] = chosen
    elif req["issue"] and not req["service_type"]:
        req["service_type"] = "General Service"
    if str(location or "").strip():
        req["location"] = location.strip()
    if side:
        req["indoor"] = side == "indoor"
    if str(notes or "").strip():
        req["notes"] = notes.strip()
    conv.state.visit_request = req

    missing = missing_detail(req)
    if missing:
        return f'Saved. Ask: "{missing}"\n\n{request_state(conv)}'
    if visits.looked_up(conv, LOOKUP_KEY):
        return (
            "Saved. If a window has been chosen, call make_new_appointment with it "
            f"(caller_confirmed='false') to read back the change.\n\n{request_state(conv)}"
        )
    if conv.state.when_given:
        return (
            "Saved. They've already said when they'd like the visit: call find_visit_time now "
            f"with that day; don't ask when.\n\n{request_state(conv)}"
        )
    return (
        "Saved. If they've already said when suits them, call find_visit_time with it now. "
        f'Otherwise ask: "{when_question(req)}"\n\n{request_state(conv)}'
    )
