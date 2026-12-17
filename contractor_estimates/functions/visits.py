"""Site-visit rules, the booking question and the CALL STATE block, shared by the booking tools.

The Book Site Visit step stays one prompt and four tools because the rules live here:
- what a visit needs before a slot is offered, asked one thing at a time: the project type,
  what the caller wants changed, the ZIP code, whether they own the home, a rough budget, when
  they hope to start, then their name, street address and number;
- whether the project fits, decided in code as soon as each detail is known: one of the four
  project types that `services_offered` names (blank: all four), a ZIP code in
  `policy_service_area` (blank: any), a homeowner when `policy_homeowners_only` says so, a
  budget at or above the project type's `policy_minimum_budgets` entry (blank: no minimum). A
  project that doesn't fit is told why and nothing is booked;
- which slot to offer: fixed start times on weekdays and Saturday mornings, from tomorrow up
  to three weeks ahead, the caller's day and time of day, one offer at a time;
- the yes-or-no question, which names the action, the project and the slot and reads back any
  number the caller gave.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv

# --- Visit slots (mock estimators' calendar: the scheduling system replaces these) --------
VISIT_TIMES = {
    0: [9, 11, 13, 15],
    1: [9, 11, 13, 15],
    2: [9, 11, 13, 15],
    3: [9, 11, 13, 15],
    4: [9, 11, 13, 15],
    5: [9, 11],
}  # weekday -> start hours; none on Sundays
MAX_DAYS_AHEAD = 21
# Words that mark a project type in `services_offered` and `policy_minimum_budgets`.
PROJECT_MARKERS = {
    "kitchen": ("kitchen",),
    "bathroom": ("bath",),
    "basement": ("basement",),
    "deck": ("deck",),
}
FREE = ("$0", "0", "free", "no charge", "none")
PROJECT_LABELS = {
    "kitchen": "kitchen",
    "bathroom": "bathroom",
    "basement": "basement finishing",
    "deck": "deck",
}
PROJECT_PLURALS = {
    "kitchen": "kitchens",
    "bathroom": "bathrooms",
    "basement": "basement finishes",
    "deck": "decks",
}
PROJECT_TYPES = (*PROJECT_LABELS, "other")
MAX_UNCLEAR_PHONE = 3

READBACK_KEY = "booking"
TIME_OF_DAY = ("morning", "afternoon", "any")
ON_YES = "When the caller agrees (a yes or an 'okay'), call book_site_visit with caller_confirmed='true'."
ANYTHING_ELSE = "Is there anything else I can help with?"
# The original's rule: a timing question is answered (by the tool) before carrying on.
OPEN_QUESTIONS = (
    "If the caller asked a question you haven't answered yet (timing, price, a wall), answer it "
    "in this reply first: for timing, call answer_timing_question now."
)


@func_description("[UTIL] Site-visit rules and booking helpers, not callable directly")
def visits(conv: Conversation):
    return "Site-visit helpers module."


# --- The request -------------------------------------------------------------


def new_request() -> dict:
    return {
        "project_type": "",
        "scope": "",
        "zip": "",
        "zip_ok": None,
        "owner": None,
        "budget": None,  # None: not given; 0: not sure; else dollars
        "start": "",
        "name": "",
        "address": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "preferred_day": "",
        "time_of_day": "any",
        "offer": None,
        "booked": None,
    }


def request(conv) -> dict:
    req = conv.state.visit_request
    return dict(req) if isinstance(req, dict) else new_request()


def save(conv, req: dict) -> None:
    conv.state.visit_request = req


def money(amount: int) -> str:
    return f"${int(amount):,}"


def _offered_text(conv) -> str:
    return dates.attr(conv, "services_offered").lower()


def project_offered(conv, project_type: str) -> bool:
    """Whether `services_offered` names this project type; blank offers all four."""
    if project_type not in PROJECT_LABELS:
        return False
    text = _offered_text(conv)
    if dates.blank(text):
        return True
    return any(word in text for word in PROJECT_MARKERS[project_type])


def offered_plurals(conv) -> str:
    """'kitchens, bathrooms and decks' for the project types offered."""
    names = [PROJECT_PLURALS[p] for p in PROJECT_LABELS if project_offered(conv, p)]
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def zip_prefixes(conv) -> tuple[str, ...]:
    """ZIP codes or prefixes from policy_service_area ("430, 431, 432"); empty means any ZIP."""
    return tuple(re.findall(r"\b\d{3,5}\b", dates.attr(conv, "policy_service_area")))


def zip_in_area(conv, zip_code) -> tuple[bool, str]:
    digits = "".join(ch for ch in str(zip_code or "") if ch.isdigit())
    if len(digits) != 5:
        return False, digits
    area = zip_prefixes(conv)
    return (not area or digits.startswith(area)), digits


def min_budget(conv, project_type: str) -> int | None:
    """Where this project type starts, from policy_minimum_budgets ("kitchen $35,000,
    bathroom $15,000"); None when it isn't listed."""
    for part in re.split(
        r"[;\n]|,\s+(?=[a-z])", dates.attr(conv, "policy_minimum_budgets").lower()
    ):
        if any(word in part for word in PROJECT_MARKERS.get(project_type, ())):
            amount = _policy_amount(part)
            if amount:
                return amount
    return None


def homeowners_only(conv) -> bool:
    return dates.attr(conv, "policy_homeowners_only").lower().startswith(("y", "true"))


def fee_line(conv) -> str:
    """The site-visit fee said at booking, from policy_site_visit_fee; "" when blank."""
    fee = dates.attr(conv, "policy_site_visit_fee")
    if dates.blank(fee):
        return ""
    if fee.lower() in FREE:
        return "The site visit is free."
    return f"The site visit is {fee}."


def project_code(value) -> str:
    """One of PROJECT_TYPES as the model passed it (case-insensitive); "" for anything else."""
    wanted = str(value or "").strip().lower()
    return wanted if wanted in PROJECT_TYPES else ""


def _policy_amount(text) -> int | None:
    """The largest dollar amount in a policy attribute ("kitchen $35,000"); None if none."""
    text = str(text or "").lower().replace(",", "")
    amounts = [
        float(n) * (1000 if k else 1)
        for n, k in re.findall(r"(\d+(?:\.\d+)?)\s*(k\b|thousand)?", text)
    ]
    return int(max(amounts)) if amounts else None


def parse_budget(value) -> int | None:
    """The top of the caller's budget in dollars as the model passed it (digits), 0 for
    'not_sure', None when empty. Raises ValueError for anything else."""
    text = str(value or "").strip().lower().replace(",", "").replace("$", "")
    if text == "not_sure":
        return 0
    if dates.blank(text):
        return None
    text = text.removesuffix(".0")
    if not text.isdigit():
        raise ValueError(text)
    return int(text)


def parse_yes_no(value) -> bool | None:
    """'yes' or 'no' as the model passed it; None for anything else."""
    text = str(value or "").strip().lower()
    return True if text == "yes" else False if text == "no" else None


def bad_values(**given) -> str:
    """What to fix when a non-empty value isn't one of its allowed values; "" when all fit."""
    for name, (value, allowed) in given.items():
        text = str(value or "").strip().lower()
        if not dates.blank(text) and text not in allowed:
            return (
                f"{name} must be one of: {', '.join(allowed)}. Pick the one that fits what the "
                "caller said (ask if it isn't clear), then call again."
            )
    return ""


def fit_failure(conv, req: dict) -> str:
    """The not-a-fit line, as said, or "" while the project can still fit."""
    pt = req["project_type"]
    if pt == "other":
        # Only the four types can be booked here; whether we do other work is the website's.
        kinds = (
            offered_plurals(conv) or "kitchens, bathrooms, basement finishes or decks"
        )
        return f"I'm sorry, I can only book site visits for {kinds.replace(' and ', ' or ')} on this call."
    if pt and not project_offered(conv, pt):
        offered = offered_plurals(conv)
        only = f"; we do {offered}" if offered else ""
        return f"I'm sorry, that project isn't one we take on{only}."
    if req["zip_ok"] is False:
        return (
            f"I'm sorry, ZIP {req['zip']} is outside our service area, so this project "
            "isn't a fit for us."
        )
    if req["owner"] is False and homeowners_only(conv):
        return (
            "I'm sorry, we work only with homeowners, so this isn't a fit unless the owner "
            "arranges the visit."
        )
    low = min_budget(conv, pt)
    if low and req["budget"] and req["budget"] < low:
        return (
            f"I'm sorry, at a budget of {money(req['budget'])} this project isn't a fit for us; "
            f"our {PROJECT_PLURALS[pt]} usually start at {money(low)}."
        )
    return ""


def missing(req: dict) -> str:
    """The next thing to ask for, or "" when a slot can be offered."""
    if not req["project_type"]:
        return "what kind of project it is (kitchen, bathroom, basement or deck)"
    if not req["scope"]:
        return "what they'd like to change ('not sure yet' is fine)"
    if not req["zip"]:
        return "the ZIP code of the home"
    if req["owner"] is None:
        return "whether they own the home"
    if req["budget"] is None:
        return "a rough budget ('not sure' is fine)"
    if not req["start"]:
        return "when they hope to start ('not sure' is fine)"
    if not req["name"]:
        return "their name"
    if not req["address"]:
        return "the street address of the home"
    if not req["phone"]:
        return "the best number to reach them"
    return ""


# --- Slots -------------------------------------------------------------------


def open_slots(conv) -> list[tuple[str, int]]:
    """Every slot that can be offered, soonest first, as (YYYY-MM-DD, start hour)."""
    today = dates.today(conv)
    out = []
    for i in range(1, MAX_DAYS_AHEAD + 1):
        day = today + timedelta(days=i)
        for h in VISIT_TIMES.get(day.weekday(), []):
            out.append((day.isoformat(), h))
    return out


def _fits(slot, day: str, part: str) -> bool:
    if day and slot[0] != day:
        return False
    if part == "morning" and slot[1] >= 12:
        return False
    if part == "afternoon" and slot[1] < 12:
        return False
    return True


def find_slot(conv, req: dict, after: dict | None = None) -> tuple[dict | None, str]:
    """The slot to offer and a note on any rule that changed the request. `after` is the slot
    the caller turned down: offer the next one after it."""
    slots = open_slots(conv)
    if after:
        slots = [s for s in slots if s > (after["date"], int(after["time"][:2]))]
    if not slots:
        return None, ""
    day, part = req["preferred_day"], req["time_of_day"]
    exact = [s for s in slots if _fits(s, day, part)]
    note = ""
    if exact:
        chosen = exact[0]
    else:
        later = [s for s in slots if (not day or s[0] >= day) and _fits(s, "", part)]
        chosen = (later or [s for s in slots if not day or s[0] >= day] or slots)[0]
        wanted = date.fromisoformat(day) if day else None
        if wanted and wanted <= dates.today(conv) and not after:
            note = "Site visits start from tomorrow; say briefly that this is the earliest."
        elif wanted and wanted.weekday() not in VISIT_TIMES:
            note = "There's no site-visit slot open that day; say so briefly and offer this instead."
        elif wanted and (wanted - dates.today(conv)).days > MAX_DAYS_AHEAD:
            note = (
                "You can book up to three weeks ahead on this call; say so briefly and offer this "
                "instead."
            )
        elif day or part != "any":
            note = "Nothing is open then; say briefly that this is the nearest."
    return {"date": chosen[0], "time": f"{chosen[1]:02d}:00"}, note


def _hour(h: int) -> str:
    if h == 12:
        return "noon"
    return f"{h % 12 or 12}{'am' if h < 12 else 'pm'}"


def say_slot(conv, offer: dict) -> str:
    """'tomorrow, Thursday, October 15th, at 9am'."""
    day = date.fromisoformat(offer["date"])
    when = dates.say_date(conv, day)
    ahead = (day - dates.today(conv)).days
    when = {0: f"today, {when}", 1: f"tomorrow, {when}"}.get(ahead, when)
    return f"{when}, at {_hour(int(offer['time'][:2]))}"


# --- What the caller hears ---------------------------------------------------


def visit_noun(req: dict) -> str:
    """'bathroom site visit', 'basement finishing site visit'."""
    label = PROJECT_LABELS.get(req["project_type"], "")
    return f"{label} site visit" if label else "site visit"


def _contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


def fields(conv, req: dict) -> list[tuple[str, str]]:
    """What the caller says yes to. The question names the visit, the slot and any number the
    caller gave; the name and address are read back only when they change."""
    return [
        ("visit", visit_noun(req)),
        ("when", say_slot(conv, req["offer"]) if req["offer"] else ""),
        ("number", _contact(req)),
        ("name", req["name"]),
        ("address", req["address"]),
    ]


def question(conv, req: dict, with_number: bool = True) -> str:
    """'Shall I book a bathroom site visit for tomorrow, Thursday, October 15th, at 9am,
    on six one four, five five five, zero one four two'."""
    when = say_slot(conv, req["offer"])
    if req["booked"]:
        q = f"Shall I move your {visit_noun(req)} to {when}"
    else:
        q = f"Shall I book a {visit_noun(req)} for {when}"
    contact = _contact(req) if with_number else ""
    return f"{q}, on {contact}" if contact else q


def say_reference(ref: str) -> str:
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    letters, _, digits = ref.partition("-")
    return f"{' '.join(letters)}, {' '.join(words[int(d)] for d in digits)}"


def budget_words(req: dict) -> str:
    if req["budget"] is None:
        return "not given"
    return "not sure" if req["budget"] == 0 else f"up to {money(req['budget'])}"


def request_state(conv) -> str:
    req = request(conv)
    gap = missing(req)
    if req["booked"] and not req["offer"]:
        nxt = "Booked. Ask if there's anything else."
    elif fit_failure(conv, req):
        nxt = "Not a fit: book nothing and promise no follow-up."
    elif gap:
        nxt = f"Ask for {gap}."
    elif req["offer"]:
        nxt = (
            "Wait for the answer to the booking question. A yes or an 'okay' is agreement. 'Hmm' "
            "or a question back: call book_site_visit with caller_confirmed='false' and ask the question it gives."
        )
    else:
        nxt = "Call find_visit_slot to get a slot to offer."
    owner = {True: "yes", False: "no", None: "not given"}[req["owner"]]
    lines = [
        "Task: book a site visit" + (" (rebooking)" if req["booked"] else ""),
        "Project: "
        + (PROJECT_LABELS.get(req["project_type"], req["project_type"]) or "not given"),
        "What they'd like changed: " + (req["scope"] or "not given"),
        "ZIP: " + (req["zip"] or "not given"),
        "Owns the home: " + owner,
        "Budget: " + budget_words(req),
        "Hopes to start: " + (req["start"] or "not given"),
        "Name: " + (req["name"] or "not given"),
        "Address: " + (req["address"] or "not given"),
        "Number: "
        + (
            "the number they're calling from"
            if req["phone_from_caller_id"]
            else (_contact(req) or "not given")
        ),
        "Visit day: " + (req["preferred_day"] or "soonest") + f", {req['time_of_day']}",
        "Offered: " + (say_slot(conv, req["offer"]) if req["offer"] else "nothing yet"),
        "Booked: " + (f"{req['booked']['ref']}" if req["booked"] else "no"),
    ]
    return confirm.call_state(lines, nxt)


# --- The shared next step ----------------------------------------------------


def offer_next(
    conv, req: dict, new_window: bool = False, after: dict | None = None, lead=""
):
    """Save the request, then say why it isn't a fit, ask for what's missing, or offer a slot
    as the booking question. `new_window` finds a fresh slot (the caller changed or turned down
    the day). `lead` is a line the reply must open with (a corrected budget or ZIP code)."""
    opener = f"{lead} " if lead else ""
    failure = fit_failure(conv, req)
    if failure:
        req["offer"] = None
        save(conv, req)
        if conv.current_flow:
            conv.exit_flow()
        return (
            f'NOT A FIT: book nothing. Say: "{failure}" Then ask if there\'s anything else. '
            "Don't offer a site visit, promise no follow-up and never suggest another budget. "
            "Only if the caller corrects a detail themselves, call start_booking and then "
            "update_project with it."
        )
    gap = missing(req)
    if gap:
        save(conv, req)
        return (
            f"{opener}Saved. Still needed: {gap}. If the caller has already said it, call the "
            f"matching tool with it now; otherwise ask for it. {OPEN_QUESTIONS}\n\n"
            f"{request_state(conv)}"
        )
    note = ""
    if new_window or not req["offer"]:
        offer, note = find_slot(conv, req, after)
        if offer is None:
            req["offer"] = None
            save(conv, req)
            return (
                f"{opener}There are no open site-visit slots in the next three weeks. Say so, and "
                "offer to take a message for the office (call start_message if they want one). "
                f"Book nothing.\n\n{request_state(conv)}"
            )
        req["offer"] = offer
    save(conv, req)
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, req))
    also = "; ".join(
        f"the {k}: {v}" for k, v in changed.items() if k in ("name", "address")
    )
    # After a change, the number is read back again only if it is what changed.
    with_number = mode == "full" or "number" in changed
    first = " ".join(x for x in (lead, note) if x)
    ask = confirm.ask_yes_no(
        question(conv, req, with_number), also if mode == "changes" else "", first
    )
    return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{request_state(conv)}"


def take_when(conv, req: dict, preferred_day, earliest, time_of_day) -> str:
    """Save the day and time of day the model passed. Returns what to fix when a value isn't
    in the form asked for or the day has passed, "" otherwise. Empty values keep what's saved."""
    part = str(time_of_day or "").strip().lower()
    if part and not dates.blank(part) and part not in TIME_OF_DAY:
        return "time_of_day must be one of: morning, afternoon, any. Call again with one of those."
    if str(earliest or "").strip().lower() == "true":
        req["preferred_day"] = ""
    elif not dates.blank(preferred_day):
        day, error = dates.check_day(conv, preferred_day)
        if error:
            return error
        req["preferred_day"] = day.isoformat()
    if part in TIME_OF_DAY:
        req["time_of_day"] = part
    return ""


def take_phone(conv, req: dict, phone_number) -> str:
    """Store a number the caller gave. Returns a retry line ('attempt N of M') for an
    unusable number, "" otherwise; the caller's own number is used when they give none."""
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_from_caller_id"] = digits, False
            return ""
        req["phone_unclear"] += 1
        return (
            f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask for "
            "the full number, starting with the area code. Then call the same tool again "
            "with whatever they say, even if it's the same."
        )
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not req["phone"] and calling:
        req["phone"], req["phone_from_caller_id"] = calling, True
    return ""
