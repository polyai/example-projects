"""Move rules, the phone range, the survey question and the CALL STATE block, shared by the
quote-and-survey tools.

The Quote and Survey step stays one prompt and five tools because the rules live here:
- what a range needs, asked one thing at a time: where from and to, the move date, the home
  size, stairs without an elevator at each end, and anything heavy or unusual;
- the range (crew size and hours by home size here; hourly rates, travel, stairs and item fees
  only from the `policy_*` attributes, functions/policy.py), and when there is no phone range,
  only a survey: long distance, four bedrooms or more, a grand piano, a hot tub or anything
  unusual, or a rate the business hasn't set;
- moves run on the days policy_move_days lists (blank: any day); hazardous materials are never
  moved;
- what a survey needs before a slot is offered: the caller's name and number, and the street
  address for an in-home survey;
- which survey slot to offer: in-home or video, their days, start hours and notice, up to two
  weeks ahead, the day (YYYY-MM-DD) and time (a time of day or HH:MM) the model passes, one
  at a time;
- the yes-or-no question, which names the survey and the slot and reads back any number the
  caller gave.
"""

import re
from datetime import date, datetime, timedelta
from typing import Any

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, hours, idnv, policy

# --- How long a move takes (prices are policy_* attributes, functions/policy.py) ----
# home size -> (movers, low hours, high hours); four bedrooms or more is priced at a survey
JOBS = {
    "studio": (2, 3, 4),
    "one_bedroom": (2, 4, 5),
    "two_bedroom": (3, 5, 7),
    "three_bedroom": (3, 7, 9),
}
SIZES = tuple(JOBS) + ("four_plus",)
SIZE_WORDS = {
    "studio": "a studio",
    "one_bedroom": "one bedroom",
    "two_bedroom": "two bedrooms",
    "three_bedroom": "three bedrooms",
    "four_plus": "four bedrooms or more",
}
PRICED_ITEMS = tuple(policy.ITEM_FEE_ATTRIBUTES)
SURVEY_ONLY_ITEMS = ("grand_piano", "hot_tub", "other")
ITEM_WORDS = {
    "upright_piano": "an upright piano",
    "safe": "a safe",
    "pool_table": "a pool table",
    "grand_piano": "a grand piano",
    "hot_tub": "a hot tub",
    "other": "an unusual item",
}

# --- Where and when we move ----------------------------------------------------------
# The local area is the policy_local_area attribute: both ends in it is a local move, priced
# by phone; anything else is long distance. Blank: every move counts as local. The days moves
# run are policy_move_days (policy.move_days; blank: any day).

# --- Surveys (TEMPLATE: set these from the estimators' calendar) -------------
# weekday -> (first start hour, last start hour); surveys start on the hour.
SURVEYS: dict[str, dict[str, Any]] = {
    "in_home": {
        "days": {0: (9, 16), 1: (9, 16), 2: (9, 16), 3: (9, 16), 4: (9, 16)},
        "notice_hours": 24,
        "minutes": 45,
        "words": "an in-home survey",
    },
    "video": {
        "days": {
            0: (8, 17),
            1: (8, 17),
            2: (8, 17),
            3: (8, 17),
            4: (8, 17),
            5: (9, 13),
        },
        "notice_hours": 2,
        "minutes": 30,
        "words": "a video survey",
    },
}
SURVEY_DAYS_AHEAD = 14
MAX_UNCLEAR_PHONE = 3

READBACK_KEY = "survey"
ON_YES = "When the caller agrees (a yes or an 'okay'), call book_survey with caller_confirmed='true'."
DAY_WORDS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
# A safety rule, not the company's choice: hazardous materials can't go on a moving truck.
HAZARD_LINE = (
    "Hazardous materials, such as fuel, gas cylinders or chemicals, can't go on a moving truck. "
    "Tell the caller that plainly, once; the rest of the move is priced without them."
)


@func_description("[UTIL] Move rules and survey helpers, not callable directly")
def moves(conv: Conversation):
    return "Move helpers module."


# --- The request -------------------------------------------------------------


def new_request(wants_survey: bool = False) -> dict:
    return {
        "from_city": "",
        "to_city": "",
        "from_local": True,
        "to_local": True,
        "move_date": "",
        "home_size": "",
        "flights_from": None,
        "flights_to": None,
        "items": None,
        "wants_survey": wants_survey,
        "survey_type": "",
        "name": "",
        "address": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "preferred_day": "",
        "preferred_time": "any",
        "offer": None,
        "booked": None,
        "range_told": "",
    }


def request(conv) -> dict:
    req = conv.state.move_request
    return dict(req) if isinstance(req, dict) else new_request()


def save(conv, req: dict) -> None:
    conv.state.move_request = req


# --- Checking what the model passed -------------------------------------------------

SURVEY_TYPES = ("in_home", "video")
ITEMS = tuple(ITEM_WORDS)


def norm_city(city) -> str:
    return policy.norm_place(city)


def is_local(conv, city) -> bool:
    """In the local area (policy_local_area); every place is local when it is blank."""
    area = policy.local_area(conv)
    if not area:
        return True
    c = norm_city(city)
    return any(re.search(rf"\b{re.escape(name)}\b", c) for name in area)


def norm_size(value) -> str | None:
    """One of SIZES, "" when empty, None for anything else."""
    v = str(value or "").strip().lower()
    if not v:
        return ""
    return v if v in SIZES else None


def to_flights(value) -> int | None | str:
    """A count of flights as digits ('0', '2'), "" when empty, None for anything else."""
    text = str(value or "").strip()
    if not text:
        return ""
    return int(text) if text.isdigit() and int(text) <= 30 else None


def items_from(value) -> list[str] | None:
    """The special items the model listed (values of ITEMS, comma-separated; a repeat is a
    second one), [] for 'none', None for anything else."""
    text = str(value or "").strip().lower()
    if text == "none":
        return []
    named = [v.strip() for v in text.split(",") if v.strip()]
    if not named or any(v not in ITEMS for v in named):
        return None
    return named


def norm_survey_type(value) -> str | None:
    """'in_home' or 'video', "" when empty, None for anything else."""
    v = str(value or "").strip().lower()
    if not v:
        return ""
    return v if v in SURVEY_TYPES else None


def say_day(conv, day: date) -> str:
    """'tomorrow, Thursday, October 15th'; 'today, ...' for today."""
    text = dates.say_date(conv, day)
    if day == dates.today(conv):
        return f"today, {text}"
    if day == dates.today(conv) + timedelta(days=1):
        return f"tomorrow, {text}"
    return text


# --- The move date ---------------------------------------------------------------


def take_move_date(conv, req: dict, value) -> str:
    """Store the move date (YYYY-MM-DD). Returns what to do when it can't be used, "" otherwise."""
    if not str(value or "").strip():
        return ""
    day, error = dates.check_day(conv, value)
    if error:
        return error
    days = policy.move_days(conv)
    if day.weekday() not in days:
        names = [d.capitalize() + "s" for d in DAY_WORDS if DAY_WORDS.index(d) in days]
        listed = (
            f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else names[0]
        )
        return (
            f"{say_day(conv, day)} isn't a day we move: moves run on {listed}. Say so, and ask "
            "for another move date."
        )
    req["move_date"] = day.isoformat()
    return ""


def say_move_date(conv, req: dict) -> str:
    return (
        say_day(conv, date.fromisoformat(req["move_date"])) if req["move_date"] else ""
    )


# --- The range ---------------------------------------------------------------------


def long_distance(req: dict) -> bool:
    return bool(req["from_city"] and req["to_city"]) and not (
        req.get("from_local", True) and req.get("to_local", True)
    )


def origin_local(req: dict) -> bool:
    return bool(req.get("from_local", True))


def survey_only_item(conv, req: dict) -> str:
    """The first item with no fixed fee: survey-only items, and priced items whose fee the
    business hasn't set."""
    for item in req["items"] or []:
        if item in SURVEY_ONLY_ITEMS or policy.item_fee(conv, item) is None:
            return item
    return ""


def no_range_reason(conv, req: dict) -> str:
    """Why this move gets no phone range, or "" (a range, or not enough said yet)."""
    if long_distance(req):
        return (
            "Long-distance moves aren't priced by phone: we do a survey, then send a written "
            "estimate."
        )
    if req["home_size"] == "four_plus":
        return "Homes with four bedrooms or more are priced at a survey, not by phone."
    item = survey_only_item(conv, req)
    if item:
        return f"A move with {ITEM_WORDS[item]} is priced at a survey, not by phone."
    movers = JOBS[req["home_size"]][0]
    if policy.hourly_rate(conv, movers) is None:
        return "We price moves at a survey rather than by phone."
    return ""


def missing_for_estimate(req: dict) -> str:
    """The next thing the range (or the no-range answer) needs, or ""."""
    if not req["from_city"]:
        return "where they're moving from (the town or city)"
    if not req["to_city"]:
        return "where they're moving to"
    if long_distance(req):
        return ""
    if not req["move_date"]:
        return "the move date"
    if not req["home_size"]:
        return "how many bedrooms the home has"
    if req["home_size"] == "four_plus":
        return ""
    if req["flights_from"] is None and req["flights_to"] is None:
        return "whether there are stairs or an elevator at each end"
    if req["flights_from"] is None:
        return "how many flights of stairs without an elevator at the old home"
    if req["flights_to"] is None:
        return "how many flights of stairs without an elevator at the new home"
    if req["items"] is None:
        return "whether they have anything heavy or unusual to move, like a piano, a safe, a pool table or a hot tub"
    return ""


def estimate(conv, req: dict) -> dict | None:
    """{'low', 'high', 'said'} for a phone range, {'low': None, 'said': reason} when there's no
    phone range, or None while something is still needed."""
    if missing_for_estimate(req):
        return None
    reason = no_range_reason(conv, req)
    if reason:
        return {"low": None, "high": None, "said": reason}
    movers, lo_h, hi_h = JOBS[req["home_size"]]
    rate = policy.hourly_rate(conv, movers) or 0
    flights = (req["flights_from"] or 0) + (req["flights_to"] or 0)
    items = req["items"] or []
    travel, stairs = policy.travel_fee(conv), policy.stair_fee(conv) * flights
    extras = travel + stairs + sum(policy.item_fee(conv, i) or 0 for i in items)
    low, high = lo_h * rate + extras, hi_h * rate + extras
    parts = ["travel"] if travel else []
    if stairs:
        parts.append("stairs")
    parts += [ITEM_WORDS[i][ITEM_WORDS[i].index(" ") + 1 :] for i in items]
    including = f", including {_and(parts)}" if parts else ""
    said = (
        f"For your move on {say_move_date(conv, req)}, the range is ${low:,} to ${high:,}: "
        f"{movers} movers for {lo_h} to {hi_h} hours{including}. It isn't binding; "
        "the binding price is the written estimate after a survey."
    )
    return {"low": low, "high": high, "said": said}


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


# --- The survey --------------------------------------------------------------------


def survey_type(req: dict) -> str:
    """In-home for a home in our local area, otherwise video, unless the caller asked."""
    if req["survey_type"]:
        return req["survey_type"]
    return "in_home" if origin_local(req) else "video"


def missing(req: dict) -> str:
    """The next thing to ask for, or "" when a survey slot can be offered."""
    gap = missing_for_estimate(req)
    if gap:
        return gap
    if not req["wants_survey"]:
        return "whether they'd like a survey"
    if not req["name"]:
        return "their name"
    if not req["phone"]:
        return "the best number to reach them"
    if survey_type(req) == "in_home" and not req["address"]:
        return (
            "the street address of the home they're moving from, for the in-home survey"
        )
    return ""


def _booked_slots(conv) -> set[str]:
    changes = (
        conv.state.mock_changes if isinstance(conv.state.mock_changes, dict) else {}
    )
    return {f"{b['date']} {b['start']}" for b in changes.get("surveys") or []}


def open_slots(conv, kind: str) -> list[tuple[str, int]]:
    """Every survey start that can be offered, soonest first, as (YYYY-MM-DD, hour)."""
    rules = SURVEYS[kind]
    now = dates.now(conv)
    earliest = now + timedelta(hours=rules["notice_hours"])
    taken = _booked_slots(conv)
    out = []
    for i in range(SURVEY_DAYS_AHEAD + 1):
        day = now.date() + timedelta(days=i)
        span = rules["days"].get(day.weekday())
        if not span:
            continue
        for h in range(span[0], span[1] + 1):
            start = datetime(day.year, day.month, day.day, h)
            if start >= earliest and f"{day.isoformat()} {h:02d}:00" not in taken:
                out.append((day.isoformat(), h))
    return out


def _fits(slot, day: str, pref: str) -> bool:
    if day and slot[0] != day:
        return False
    if pref == "morning":
        return slot[1] < 12
    if pref == "afternoon":
        return slot[1] >= 12
    if pref == "evening":
        return slot[1] >= 16
    at = dates.hhmm(pref)
    if at:
        return slot[1] == at.hour and at.minute == 0
    return True


def find_slot(conv, req: dict, after: dict | None = None) -> tuple[dict | None, str]:
    """The slot to offer and a note on any rule that changed the request. `after` is the slot
    the caller turned down: offer the next one after it."""
    kind = survey_type(req)
    slots = open_slots(conv, kind)
    if after:
        slots = [s for s in slots if s > (after["date"], int(after["start"][:2]))]
    if not slots:
        return None, ""
    day, pref = req["preferred_day"], req["preferred_time"]
    exact = [s for s in slots if _fits(s, day, pref)]
    note = ""
    if exact:
        chosen = exact[0]
    else:
        same_day = [s for s in slots if day and s[0] == day]
        later = [s for s in slots if (not day or s[0] >= day) and _fits(s, "", pref)]
        chosen = (
            same_day or later or [s for s in slots if not day or s[0] >= day] or slots
        )[0]
        wanted = date.fromisoformat(day) if day else None
        rules = SURVEYS[kind]
        if same_day:
            note = "That time isn't free that day; say briefly this is the closest that day."
        elif wanted and wanted.weekday() not in rules["days"]:
            note = (
                f"{rules['words'][0].upper()}{rules['words'][1:]} isn't possible on a "
                f"{wanted.strftime('%A')}; say so briefly and offer this instead."
            )
        elif wanted and (wanted - dates.today(conv)).days > SURVEY_DAYS_AHEAD:
            note = "We book surveys up to two weeks ahead; say so briefly and offer this instead."
        elif wanted and wanted <= dates.today(conv) + timedelta(days=1):
            note = (
                f"{rules['words'][0].upper()}{rules['words'][1:]} needs {rules['notice_hours']} "
                "hours' notice; say so briefly and offer this instead."
            )
        elif day or pref != "any":
            note = "Nothing is free then; say briefly that this is the nearest."
    return {"date": chosen[0], "start": f"{chosen[1]:02d}:00", "kind": kind}, note


def say_slot(conv, offer: dict) -> str:
    """'Monday, November 2nd at 9am'."""
    day = say_day(conv, date.fromisoformat(offer["date"]))
    return f"{day} at {hours.say_time(int(offer['start'][:2]) * 60)}"


# --- What the caller hears ---------------------------------------------------------


def _contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


def fields(conv, req: dict) -> list[tuple[str, str]]:
    """What the caller says yes to. The question names the survey, the slot and any number
    the caller gave; the name and address are said again only when they change."""
    return [
        ("survey", SURVEYS[survey_type(req)]["words"]),
        ("when", say_slot(conv, req["offer"]) if req["offer"] else ""),
        ("number", _contact(req)),
        ("name", req["name"]),
        ("address", req["address"] if survey_type(req) == "in_home" else ""),
    ]


def question(conv, req: dict, with_number: bool = True) -> str:
    """'Shall I book an in-home survey for Monday, November 2nd at 9am, on six one two, five
    five five, zero one four two'."""
    when = say_slot(conv, req["offer"])
    words = SURVEYS[req["offer"]["kind"]]["words"]
    if req["booked"]:
        q = f"Shall I move your {words.split(' ', 1)[1]} to {when}"
    else:
        q = f"Shall I book {words} for {when}"
    contact = _contact(req) if with_number else ""
    return f"{q}, on {contact}" if contact else q


def request_state(conv) -> str:
    req = request(conv)
    gap = missing(req)
    est = estimate(conv, req)
    if req["booked"] and not req["offer"]:
        nxt = "Booked. Ask if there's anything else."
    elif gap == "whether they'd like a survey":
        nxt = (
            f"Ask if they'd like {SURVEYS[survey_type(req)]['words']}. If yes, call "
            "find_survey_slot (with any day or kind they asked for). If they only wanted a price, "
            "ask if there's anything else."
        )
    elif gap:
        nxt = f"Ask for {gap}."
    elif req["offer"]:
        nxt = (
            "Wait for the answer to the booking question. A yes or an 'okay' is agreement. 'Hmm' "
            "or a question back: call book_survey with caller_confirmed='false' and ask the question it gives."
        )
    else:
        nxt = "Call find_survey_slot to get a slot to offer."
    flights = (
        f"{req['flights_from']} at the old home, {req['flights_to']} at the new"
        if req["flights_from"] is not None or req["flights_to"] is not None
        else "not given"
    )
    items = req["items"]
    lines = [
        "Task: a moving price and a survey" + (" (rebooking)" if req["booked"] else ""),
        "From: " + (req["from_city"] or "not given"),
        "To: " + (req["to_city"] or "not given"),
        "Move date: " + (say_move_date(conv, req) or "not given"),
        "Home: " + (SIZE_WORDS.get(req["home_size"], "") or "not given"),
        "Flights without an elevator: " + flights,
        "Special items: "
        + (
            "not asked"
            if items is None
            else (", ".join(ITEM_WORDS[i] for i in items) or "none")
        ),
        "Range: " + (est["said"] if est else "not yet"),
        "Survey: "
        + (SURVEYS[survey_type(req)]["words"] if req["wants_survey"] else "not asked"),
        "Name: " + (req["name"] or "not given"),
        "Number: "
        + (
            "the number they're calling from"
            if req["phone_from_caller_id"]
            else (_contact(req) or "not given")
        ),
        "Address: " + (req["address"] or "not given"),
        "When suits: "
        + (req["preferred_day"] or "soonest")
        + f", {req['preferred_time']}",
        "Offered: " + (say_slot(conv, req["offer"]) if req["offer"] else "nothing yet"),
        "Booked: " + (say_slot(conv, req["booked"]) if req["booked"] else "no"),
    ]
    return confirm.call_state(lines, nxt)


# --- The shared next step ----------------------------------------------------------


def offer_next(
    conv, req: dict, new_slot: bool = False, after: dict | None = None, lead: str = ""
):
    """Save the request, then say the range once it's known, ask for what's missing, or offer a
    survey slot as the booking question. `new_slot` finds a fresh slot (the caller changed or
    turned down the day). `lead` is a line to say first."""
    lead = f"{lead} " if lead else ""
    est = estimate(conv, req)
    news = ""
    if est and est["said"] != req["range_told"]:
        req["range_told"] = est["said"]
        if est["low"] is None:
            news = (
                f'No phone range for this move. Say: "{est["said"]}" Never give a price, range or '
                "ballpark of any kind. "
            )
        else:
            news = (
                f'Tell the caller the range, in these words: "{est["said"]}" Never give any other '
                "price, discount, guarantee or price match. "
            )
    gap = missing(req)
    if gap:
        req["offer"] = None if not req["booked"] else req["offer"]
        save(conv, req)
        if gap == "whether they'd like a survey":
            kind = SURVEYS[survey_type(req)]["words"]
            return (
                f"{lead}{news}Then ask if they'd like {kind}. If they say yes, or "
                "already asked for one, call find_survey_slot with the kind and any day they "
                "asked for. If they only wanted a price, ask if there's anything else.\n\n"
                f"{request_state(conv)}"
            )
        if news and est and req["wants_survey"]:
            return (
                f"{lead}{news}They want a survey: in the same reply, ask for {gap}.\n\n"
                f"{request_state(conv)}"
            )
        return (
            f"{lead}{news}Saved. Still needed: {gap}. If the caller has already said it, call the "
            f"matching tool with it now; otherwise ask for it.\n\n{request_state(conv)}"
        )
    note = ""
    if new_slot or not req["offer"]:
        offer, note = find_slot(conv, req, after)
        if offer is None:
            req["offer"] = None
            save(conv, req)
            return (
                f"{lead}{news}There are no survey slots in the next two weeks. Say so, and offer "
                "to take a message for the office (call start_message if they want one). Book "
                f"nothing.\n\n{request_state(conv)}"
            )
        req["offer"] = offer
    save(conv, req)
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, req))
    also = "; ".join(
        f"the {k}: {v}" for k, v in changed.items() if k in ("name", "address")
    )
    # After a change, the number is read back again only if it is what changed.
    with_number = mode == "full" or "number" in changed
    first = " ".join(x for x in (lead.strip(), news.strip(), note) if x)
    ask = confirm.ask_yes_no(
        question(conv, req, with_number), also if mode == "changes" else "", first
    )
    return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{request_state(conv)}"


TIME_VALUES = (
    f"time must be one of: {', '.join(dates.TIMES_OF_DAY)}, or HH:MM in 24-hour form (2:30pm "
    "is 14:30). If the caller didn't say am or pm and it isn't clear, ask them, then call again."
)


def take_when(conv, req: dict, day, time, earliest: bool = False) -> str:
    """Save the survey date (YYYY-MM-DD) and time (a time of day or HH:MM) the model passed;
    `earliest` clears the day for the soonest. Returns what to fix, "" when both are fine."""
    pref = ""
    if str(time or "").strip():
        part, at = dates.time_of_day(time), dates.hhmm(time)
        if not part and not at:
            return TIME_VALUES
        pref = part or at.strftime("%H:%M")
    wanted = None
    if str(day or "").strip() and not earliest:
        wanted, error = dates.check_day(conv, day)
        if error:
            return error
    if earliest:
        req["preferred_day"] = ""
    elif wanted:
        req["preferred_day"] = wanted.isoformat()
    if pref:
        req["preferred_time"] = pref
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
            "the full number, including the area code. Then call the same tool again "
            "with whatever they say, even if it's the same."
        )
    calling = conv.state.caller_phone or ""
    if not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_from_caller_id"] = calling, True
    return ""
