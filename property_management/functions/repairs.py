"""Repair requests: categories, priorities, response times, the roster check and the question.

Shared by start_repair and the report_repair flow tools (update_repair, update_location,
update_contact, create_work_order, send_text_confirmation). Every rule a work order follows
lives here, not in a prompt:
- the priority: a hazard decides it (no heat in the heating season below the
  policy_no_heat_emergency_below_f temperature is an emergency; other no-heat is high);
  otherwise the model's suggestion from the topic's guide, never "emergency" on a caller's
  say-so;
- common areas (garage, pool, snow, hallways): no entry or pets questions;
- the follow-up questions the tool owns (a car in the garage, the temperature inside);
- the response time each priority promises (policy_response_times), worked out from today;
- the yes-or-no question, and what changed since the caller heard it.
The response times, heating season and no-heat temperature are policy_* attributes
(functions/policy.py) for the business to confirm.
"""

import re
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv, policy

CATEGORIES = {
    "plumbing": "plumbing",
    "electrical": "electrical",
    "hvac": "heating and cooling",
    "structural": "structural",
    "pest_control": "pest control",
    "appliance": "appliance",
    "security_vandalism": "security",
    "garage_door": "garage door",
    "gas_or_smell": "smell",
    "intercom": "intercom",
    "keys_and_fobs": "keys and fobs",
    "pool": "pool",
    "snow_removal": "snow removal",
}
# Always common-area jobs: no entry or pets questions.
COMMON_AREA_CATEGORIES = ("garage_door", "pool", "snow_removal")
HAZARDS = (
    "none", "no_heat", "gas_smell", "carbon_monoxide_alarm", "fire_or_smoke",
    "sparking_or_burning", "flooding_or_ceiling_leak", "sewage_backup", "no_heat_freezing",
    "break_in", "cannot_lock_unit", "person_trapped",
)  # fmt: skip
PRIORITIES = ("emergency", "high", "medium", "low")
MAX_LOCATION_MISSES = 3
MAX_UNCLEAR_PHONE = 3
READBACK_KEY = "work_order"
TEXT_KEY = "text"
SMS_TEMPLATE = "work_order_confirmation"  # config/sms_templates.yaml; off by default
ON_YES = "When the caller agrees (a yes or an 'okay'), call create_work_order with caller_confirmed='true'."
CAR_QUESTION = "Is any car stuck inside or blocked in?"
# The first question for each problem, asked by the tool so the priority is set on the answer,
# not on a guess. The topics hold the other follow-ups.
TRIAGE = {
    "plumbing": "Is the water dripping, running or flooding?",
    "electrical": "Is the whole apartment out, or just part of it?",
    "hvac": "Is there any heat or air coming out at all?",
    "structural": "Is anything broken, or at risk of falling?",
    "pest_control": "What kind of pest is it, and where are you seeing it?",
    "security_vandalism": "Is anyone in danger right now?",
    "garage_door": CAR_QUESTION,
    "gas_or_smell": "Where is the smell coming from?",
    "intercom": "Is it the handset in your apartment, or the panel at the entrance?",
    "keys_and_fobs": "Are you locked out right now?",
    "pool": "Is it the gate, the water or the equipment?",
    "snow_removal": "Is an entrance or exit blocked?",
}
NO_HEAT_QUESTION = "Is there any heat at all?"
TEMP_QUESTION = "How warm is it inside right now, roughly?"


@func_description("[UTIL] Repair request helpers, not callable directly")
def repairs(conv: Conversation):
    return "Repair request helpers module."


# --- Values -----------------------------------------------------------------


def category_of(value) -> str:
    """A category code exactly as passed (any case), or "" when it isn't one."""
    text = str(value or "").strip().lower()
    return text if text in CATEGORIES else ""


def hazard_of(value) -> str:
    """A hazard code exactly as passed (any case); 'none' for blank; "" for anything else."""
    text = str(value or "").strip().lower()
    if not text:
        return "none"
    return text if text in HAZARDS else ""


def temperature_of(value) -> int | None:
    """The model's whole-number Fahrenheit ('60'); None for blank or anything else."""
    text = str(value or "").strip()
    if not re.fullmatch(r"-?\d{1,3}", text) or int(text) == 0:
        return None
    return int(text)


def normalise_unit(text) -> str:
    """The model's apartment ('302', '3c' -> '3C', '0302' -> '302') or 'common area'; ""
    when it isn't an apartment number of letters and digits."""
    raw = str(text or "").strip()
    if raw.lower() in ("common area", "common_area"):
        return "common area"
    if not re.fullmatch(r"[0-9A-Za-z]{1,6}", raw):
        return ""
    return str(int(raw)) if raw.isdigit() else raw.upper()


# --- The request ------------------------------------------------------------


def new_request() -> dict:
    return {
        "category": "",
        "summary": "",
        "hazard": "none",
        "temp": None,
        "priority_hint": "",
        "triage_asked": False,
        "triage_done": False,
        "temp_asked": False,
        "building": "",
        "unit": "",
        "location_ok": False,
        "location_misses": 0,
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "entry": "",
        "pets": "",
        "ticket": "",
        "priority": "",
        "target": "",
        "texted": False,
    }


def request(conv) -> dict:
    req = conv.state.repair
    return {**new_request(), **req} if isinstance(req, dict) else new_request()


def save(conv, req: dict) -> None:
    conv.state.repair = req


def common_area(req: dict) -> bool:
    return req["category"] in COMMON_AREA_CATEGORIES or req["unit"] == "common area"


def priority(conv, req: dict) -> str:
    """The final priority. A hazard decides it; otherwise the model's suggestion, capped at
    high: nothing is an emergency because someone says so."""
    if req["hazard"] == "no_heat":
        cold = req["temp"] is None or req["temp"] < policy.no_heat_below_f(conv)
        season = policy.in_heating_season(conv, dates.today(conv))
        return "emergency" if season and cold else "high"
    hint = req["priority_hint"] if req["priority_hint"] in PRIORITIES else "medium"
    return "high" if hint == "emergency" else hint


def place(req: dict) -> str:
    if req["unit"] == "common area":
        return f"the common area at {req['building']}"
    return f"{req['building']} apartment {req['unit']}"


def contact(req: dict) -> str:
    if not req["phone"]:
        return ""
    if req["phone_from_caller_id"]:
        return "the number you're calling from"
    return idnv.spell_phone(req["phone"])


def missing(req: dict) -> str:
    """What the request still needs, in order; "" when it's ready for the question."""
    if not req["category"]:
        return "what the problem is (call update_repair with it)"
    if req["triage_asked"] and not req["triage_done"]:
        return (
            "the answer to the tool's question about the problem (call update_repair with it "
            "and the priority the topic's guide gives)"
        )
    if not req["building"] or not req["unit"] or not req["location_ok"]:
        return (
            "which building and apartment they're in, in one question (call update_location "
            "with them; for a hallway, garage or other shared space, the unit is 'common area')"
        )
    if not req["name"]:
        return "their name (call update_contact with it)"
    if not req["phone"]:
        return "the best number to reach them (call update_contact with it)"
    if not common_area(req) and not req["entry"]:
        return (
            "whether maintenance may go in if nobody's home (call update_contact with 'yes' or "
            "'no'; 'I want to be home' is a no)"
        )
    if not common_area(req) and not req["pets"]:
        return "whether they have any pets (call update_contact with it)"
    return ""


def tool_question(req: dict) -> str:
    """A follow-up question the tool asks itself, once; "" when none is due."""
    if req["category"] and not req["triage_asked"]:
        req["triage_asked"] = True
        return (
            NO_HEAT_QUESTION if req["hazard"] == "no_heat" else TRIAGE[req["category"]]
        )
    if req["hazard"] == "no_heat" and not req["temp_asked"]:
        # Its own question, after the heat one; a temperature the caller gave is checked.
        req["temp_asked"] = True
        if req["temp"] is not None:
            return f"And it's about {req['temp']} degrees inside right now?"
        return TEMP_QUESTION
    return ""


def triage_needed(req: dict, already_answered: bool) -> bool:
    """Whether the tool still has to ask its first question about the problem.
    `already_answered` is the model's flag that the caller has already answered it."""
    if req["triage_asked"] or not req["category"]:
        return False
    if req["hazard"] == "no_heat":
        return True
    return req["category"] in TRIAGE and not already_answered


def question(req: dict) -> str:
    """'Shall I put in a plumbing work order for Juniper House apartment 302, with callback
    three one two, five five five, zero one four two'."""
    q = f"Shall I put in {_a(CATEGORIES[req['category']])} work order for {place(req)}"
    if req["phone"] and not req["phone_from_caller_id"]:
        q += f", with callback {idnv.spell_phone(req['phone'])}"
    return q


def _a(word: str) -> str:
    return ("an " if word[0] in "aeiou" else "a ") + word


def fields(req: dict) -> list[tuple[str, str]]:
    return [
        ("problem", CATEGORIES.get(req["category"], "")),
        ("where", place(req) if req["location_ok"] else ""),
        ("name", req["name"]),
        ("number", contact(req)),
        ("entry", "" if common_area(req) else req["entry"]),
        ("pets", "" if common_area(req) else req["pets"]),
    ]


def next_step(conv, req: dict, lead: str = ""):
    """What the model does next: a tool question, the next missing detail, or the yes-or-no
    question."""
    head = f"{lead} " if lead else ""
    asked = tool_question(req)
    save(conv, req)
    if asked:
        return (
            f"{head}Saved. Ask, as its own question: '{asked}' Then call update_repair with "
            "the answer and the priority the topic's guide gives. If the caller has already "
            "answered it, don't ask: call update_repair again now. Don't ask for the building, "
            f"name or number yet.\n\n{request_state(conv)}"
        )
    gap = missing(req)
    if gap:
        return (
            f"{head}Saved so far. Ask only for {gap}. Don't name a priority or a time yet."
            f"\n\n{request_state(conv)}"
        )
    flds = fields(req)
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, flds)
    also = ""
    if mode == "changes":
        said_in_q = {"problem", "where", "number"}
        also = ", ".join(f"{k}: {v}" for k, v in changed.items() if k not in said_in_q)
    ask = confirm.ask_yes_no(question(req), also, lead)
    return f"NOT CREATED YET. {ask} {ON_YES}\n\n{request_state(conv)}"


# --- Response times ---------------------------------------------------------


def _business_days_ahead(day: date, n: int) -> date:
    while n:
        day += timedelta(days=1)
        if day.weekday() < 5:
            n -= 1
    return day


def _day(day: date) -> str:
    return f"{day.strftime('%A')}, {day.strftime('%B')} {dates.ordinal(day.day)}"


def _hour(moment: datetime) -> str:
    h = moment.hour % 12 or 12
    return f"{h}{'am' if moment.hour < 12 else 'pm'}"


def say_ticket(ticket: str) -> str:
    """'LR-30418' -> 'L R, three zero four one eight'."""
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    digits = re.sub(r"\D", "", ticket)
    return "L R, " + " ".join(words[int(d)] for d in digits)


def target(conv, final: str) -> tuple[str, str]:
    """(what the priority promises, as a sentence part; the same for the text), from
    policy_response_times. No time set for the priority: no promise, the team arranges it."""
    rule = policy.response_times(conv).get(final)
    if not rule:
        return (
            "the maintenance team will arrange the visit with you",
            "the maintenance team will arrange the visit",
        )
    unit, n = rule
    now = dates.now(conv)
    if unit == "hours":
        t = now + timedelta(hours=n)
        when = f"by {_day(t.date())} at {_hour(t)}"
        span = f"{n} hours"
    elif unit == "business_days":
        when = f"by the end of {_day(_business_days_ahead(now.date(), n))}"
        span = f"{n} business days" if n != 1 else "one business day"
    else:
        when = f"by {_day(now.date() + timedelta(days=n))}"
        span = f"{n} days" if n != 1 else "one day"
    return (
        f"we aim to have a technician there within {span}, {when}",
        f"a technician within {span}, {when}",
    )


def done_line(conv, req: dict, ticket: str, final: str) -> tuple[str, str]:
    """(what the caller hears once the work order exists; the target for the text). An
    emergency-priority order is then put through to the on-call team by create_work_order."""
    spoken = say_ticket(ticket)
    if final == "emergency":
        return (
            f"Your work order number is {spoken}, and it's emergency priority.",
            "emergency priority, passed to the on-call team",
        )
    said, text = target(conv, final)
    line = f"Your ticket number is {spoken}. It's {final} priority, so {said}."
    if (
        not common_area(req)
        and req["entry"] == "no"
        and final != "low"
        and "within" in said
    ):
        line += (
            " Since you'd like to be home for the visit, the time will be arranged with you "
            "within that window."
        )
    return line, text


def text_question(req: dict, spell: bool = False) -> str:
    """The text's yes-or-no question. The number was read back in the work order question
    (or is the calling number), so it isn't read again unless it's a new one."""
    if spell:
        return f"Shall I text these details to {idnv.spell_phone(req['phone'])}"
    if req["phone_from_caller_id"]:
        return "Shall I text these details to the number you're calling from"
    return "Shall I text these details to the same number"


# --- Call state -------------------------------------------------------------


def request_state(conv) -> str:
    req = request(conv)
    if req["ticket"]:
        nxt = (
            f"Work order {req['ticket']} is open; never create it again. Ask if there's "
            "anything else."
        )
    else:
        gap = missing(req)
        nxt = (
            f"Ask for {gap}."
            if gap
            else "Wait for the answer to the work order question. A yes or an 'okay' is agreement."
        )
    lines = [
        "Task: a repair request",
        "Problem: "
        + (
            f"{CATEGORIES[req['category']]} ({req['summary'] or 'no summary'})"
            if req["category"]
            else "not given"
        ),
        "Where: " + (place(req) if req["location_ok"] else "not checked yet"),
        "Name: " + (req["name"] or "not given"),
        "Number: " + (contact(req) or "not given"),
    ]
    if not common_area(req):
        lines.append("Entry if nobody's home: " + (req["entry"] or "not asked"))
        lines.append("Pets: " + (req["pets"] or "not asked"))
    return confirm.call_state(lines, nxt)
