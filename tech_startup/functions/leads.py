"""Sales enquiries: a lead for the sales team, or a demo booked on the spot.

Shared by start_sales_enquiry and the sales_enquiry flow's tools (update_lead, find_demo_slot,
save_lead). The rules live here:
- what a lead needs, asked one thing at a time: what they're looking for, their name, their
  company, and a way to reach them (an email or a number; a demo needs an email for the invite);
- whether they want a demo now or just to leave their details;
- which demo slot to offer: fixed start times on weekdays, from tomorrow up to two weeks ahead,
  the caller's day and time of day, one offer at a time;
- the one question before a write, naming the action, the person and the contact or slot.

No price, discount or contract term is ever given or promised here: pricing questions are
answered from the website or become the lead. Nobody is promised a call back or a reply time.

TEMPLATE: DEMO_TIMES is the mock demo calendar; the business's calendar replaces it.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, dates, idnv

DEMO_TIMES = {
    0: [10, 11, 14, 15],
    1: [10, 11, 14, 15],
    2: [10, 11, 14, 15],
    3: [10, 11, 14, 15],
    4: [10, 11, 14],
}
MAX_DAYS_AHEAD = 14
TIME_OF_DAY = ("morning", "afternoon", "any")
MAX_UNCLEAR = 3
READBACK_KEY = "sales_lead"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)
ON_YES = "On a yes or an acknowledgement ('okay', 'sure'), call save_lead with caller_confirmed='true'."


@func_description("[UTIL] Sales lead and demo helpers, not callable directly")
def leads(conv: Conversation):
    return "Sales lead helpers module."


# --- The lead ------------------------------------------------------------------


def new_lead() -> dict:
    return {
        "need": "",
        "name": "",
        "company": "",
        "email": "",
        "email_unclear": 0,
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "wants_demo": None,
        "preferred_day": "",
        "time_of_day": "any",
        "offer": None,
        "saved": None,
    }


def lead(conv) -> dict:
    current = conv.state.sales_lead
    return {**new_lead(), **current} if isinstance(current, dict) else new_lead()


def save(conv, current: dict) -> None:
    conv.state.sales_lead = current


def norm_email(value) -> str:
    """The address as written ('sam.rivera@example.com'), lowercased; "" if it isn't one."""
    text = re.sub(r"\s+", "", str(value or "")).strip(".,").lower()
    return text if _EMAIL.match(text) else ""


def parse_yes_no(value) -> bool | None:
    text = str(value or "").strip().lower()
    return True if text == "yes" else False if text == "no" else None


def _clean(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if dates.blank(text) else text


def take_details(conv, current: dict, name, company, email, phone_number, need) -> str:
    """Store what was said. Returns a retry line for an unusable email or number, "" otherwise."""
    if _clean(name):
        current["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in _clean(name).split()
        )
    if _clean(company):
        current["company"] = _clean(company)
    if _clean(need):
        current["need"] = _clean(need)
    if _clean(email):
        address = norm_email(email)
        if address:
            current["email"] = address
        else:
            current["email_unclear"] += 1
            return (
                f"NOT A FULL EMAIL ADDRESS (attempt {current['email_unclear']} of {MAX_UNCLEAR}): "
                "ask them to spell it out. Then call update_lead again with it written as an "
                "address, even if it's the same."
            )
    if _clean(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            current["phone"], current["phone_from_caller_id"] = digits, False
        else:
            current["phone_unclear"] += 1
            return (
                f"NOT A FULL NUMBER (attempt {current['phone_unclear']} of {MAX_UNCLEAR}): ask "
                "for the full number, starting with the area code. Then call update_lead again "
                "with whatever they say, even if it's the same."
            )
    return ""


def too_many_misses(current: dict) -> bool:
    return (
        current["email_unclear"] >= MAX_UNCLEAR
        or current["phone_unclear"] >= MAX_UNCLEAR
    )


def missing(current: dict) -> str:
    """The next thing to ask for, or "" when the lead can be saved or a slot offered."""
    if not current["need"]:
        return "what they're looking for (a demo, pricing, or what they want the product for)"
    if not current["name"]:
        return "their name"
    if not current["company"]:
        return "the company they're with"
    if current["wants_demo"] is None:
        return "whether they'd like to book a demo now, or just leave their details for the sales team"
    if current["wants_demo"] and not current["email"]:
        return "their work email, for the demo invite"
    if not current["email"] and not current["phone"]:
        return "the best email or number to reach them"
    return ""


# --- Demo slots ------------------------------------------------------------------


def open_slots(conv) -> list[tuple[str, int]]:
    """Every demo slot that can be offered, soonest first, as (YYYY-MM-DD, start hour)."""
    today = dates.today(conv)
    out = []
    for i in range(1, MAX_DAYS_AHEAD + 1):
        day = today + timedelta(days=i)
        out += [(day.isoformat(), h) for h in DEMO_TIMES.get(day.weekday(), [])]
    return out


def _fits(slot, day: str, part: str) -> bool:
    if day and slot[0] != day:
        return False
    if part == "morning" and slot[1] >= 12:
        return False
    return not (part == "afternoon" and slot[1] < 12)


def find_slot(
    conv, current: dict, after: dict | None = None
) -> tuple[dict | None, str]:
    """The slot to offer, and a note when it isn't exactly what was asked for. `after` is the
    slot the caller turned down: offer the next one after it."""
    slots = open_slots(conv)
    if after:
        slots = [s for s in slots if s > (after["date"], int(after["time"][:2]))]
    if not slots:
        return None, ""
    day, part = current["preferred_day"], current["time_of_day"]
    exact = [s for s in slots if _fits(s, day, part)]
    if exact:
        chosen, note = exact[0], ""
    else:
        later = [s for s in slots if (not day or s[0] >= day) and _fits(s, "", part)]
        chosen = (later or [s for s in slots if not day or s[0] >= day] or slots)[0]
        note = "Nothing is open then; say briefly that this is the nearest."
        if day and date.fromisoformat(day) <= dates.today(conv):
            note = "Demos start from tomorrow; say briefly that this is the earliest."
        elif day and date.fromisoformat(day).weekday() not in DEMO_TIMES:
            note = (
                "We don't run demos at weekends; say so briefly and offer this instead."
            )
        elif (
            day and (date.fromisoformat(day) - dates.today(conv)).days > MAX_DAYS_AHEAD
        ):
            note = "We book demos up to two weeks ahead; say so briefly and offer this instead."
    return {"date": chosen[0], "time": f"{chosen[1]:02d}:00"}, note


def _hour(h: int) -> str:
    return "noon" if h == 12 else f"{h % 12 or 12}{'am' if h < 12 else 'pm'}"


def say_slot(conv, offer: dict) -> str:
    """'tomorrow, Thursday, October 15th, at 10am'."""
    day = date.fromisoformat(offer["date"])
    when = dates.say_date(conv, day)
    when = {1: f"tomorrow, {when}"}.get((day - dates.today(conv)).days, when)
    return f"{when}, at {_hour(int(offer['time'][:2]))}"


def take_when(conv, current: dict, preferred_day, time_of_day) -> str:
    """Save the day and time of day. Returns what to fix, "" otherwise."""
    part = str(time_of_day or "").strip().lower()
    if part and not dates.blank(part) and part not in TIME_OF_DAY:
        return "time_of_day must be one of: morning, afternoon, any. Call again with one of those."
    if not dates.blank(preferred_day):
        day, error = dates.check_day(conv, preferred_day)
        if error:
            return error
        current["preferred_day"] = day.isoformat()
    if part in TIME_OF_DAY:
        current["time_of_day"] = part
    return ""


# --- What the caller hears ----------------------------------------------------------


def contact(current: dict) -> str:
    """What the question reads back: the email, else a number the caller gave."""
    if current["email"]:
        return current["email"]
    if current["phone"] and not current["phone_from_caller_id"]:
        return idnv.spell_phone(current["phone"])
    if current["phone"]:
        return "the number you're calling from"
    return ""


def fields(conv, current: dict) -> list[tuple[str, str]]:
    return [
        ("name", current["name"]),
        ("company", current["company"]),
        ("contact", contact(current)),
        ("need", current["need"]),
        ("when", say_slot(conv, current["offer"]) if current["offer"] else ""),
    ]


def question(conv, current: dict) -> str:
    """'Shall I book a demo for Sam Rivera at Acme for tomorrow, Thursday, October 15th, at
    10am, with the invite to sam@acme.com', or 'Shall I pass your details to the sales team for
    Sam Rivera at Acme, on sam@acme.com'."""
    who = f"{current['name']} at {current['company']}"
    if current["offer"]:
        return (
            f"Shall I book a demo for {who} for {say_slot(conv, current['offer'])}, with the "
            f"invite to {current['email']}"
        )
    return (
        f"Shall I pass your details to the sales team for {who}, on {contact(current)}"
    )


def lead_state(conv) -> str:
    current = lead(conv)
    gap = missing(current)
    if current["saved"]:
        nxt = "Saved. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call update_lead with it."
    elif current["wants_demo"] and not current["offer"]:
        nxt = "Call find_demo_slot to get a slot to offer."
    else:
        nxt = (
            "Wait for the answer to the question. A yes or an acknowledgement ('okay', 'sure') is "
            "a yes: call save_lead with caller_confirmed='true'. A hedge or a question back: "
            "answer or wait, then call save_lead with caller_confirmed='false'."
        )
    demo = {True: "yes", False: "no, details only", None: "not asked yet"}[
        current["wants_demo"]
    ]
    lines = [
        "Task: a sales enquiry",
        "Looking for: " + (current["need"] or "not given"),
        "Name: " + (current["name"] or "not given"),
        "Company: " + (current["company"] or "not given"),
        "Email: " + (current["email"] or "not given"),
        "Number: "
        + (
            "the caller ID"
            if current["phone_from_caller_id"]
            else (
                idnv.spell_phone(current["phone"]) if current["phone"] else "not given"
            )
        ),
        "Demo: " + demo,
        "Offered: "
        + (say_slot(conv, current["offer"]) if current["offer"] else "nothing yet"),
    ]
    return confirm.call_state(lines, nxt)


# --- The shared next step ----------------------------------------------------------


def ask(conv, current: dict, lead_line: str = "") -> str:
    """Save, then ask for what's missing, point to a slot, or ask the write's question."""
    save(conv, current)
    gap = missing(current)
    if gap:
        return f"Saved so far. Ask for {gap}, then call update_lead with it.\n\n{lead_state(conv)}"
    if current["wants_demo"] and not current["offer"]:
        return f"Details saved. Call find_demo_slot now.\n\n{lead_state(conv)}"
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, current))
    also = "; ".join(f"the {k}: {v}" for k, v in changed.items() if k == "need")
    q = question(conv, current)
    said = confirm.ask_yes_no(q, also if mode == "changes" else "", lead_line)
    return f"NOT SAVED YET. {said} {ON_YES}\n\n{lead_state(conv)}"


def start(conv, need: str = "") -> str:
    """Open a sales enquiry and enter the flow. Kept: anything already said on this call."""
    off = connector_flows.gate(conv, "sales_enquiry")
    if off:
        return off
    current = lead(conv)
    if conv.current_flow == "sales_enquiry" and not current["saved"]:
        return f"You're already on this enquiry; carry on with update_lead.\n\n{lead_state(conv)}"
    fresh = new_lead()
    if current["saved"]:
        for key in ("name", "company", "email", "phone", "phone_from_caller_id"):
            fresh[key] = current[key]
    if _clean(need):
        fresh["need"] = _clean(need)
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if calling and not fresh["phone"]:
        fresh["phone"], fresh["phone_from_caller_id"] = calling, True
    save(conv, fresh)
    conv.goto_flow("sales_enquiry")
    return (
        "Take the sales enquiry. If they've already said what they're looking for, their name, "
        "company, email or number, or that they want a demo, call update_lead with it now; "
        "otherwise ask for what the NEXT line says. Give no price, discount or contract term "
        "that isn't in your knowledge base, and never promise a call back or a reply time."
        f"\n\n{lead_state(conv)}"
    )
