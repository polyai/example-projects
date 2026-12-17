"""Visit rules, the booking question and the CALL STATE block, shared by the booking tools.

The Book Visit step stays one prompt and four tools because the rules live here:
- what a visit needs before a window is offered, asked one thing at a time: what it's for and
  the trade (heating and cooling, plumbing or electrical), for no heat or no cooling the indoor
  temperature and who is home, the ZIP code (in the service area), then the caller's name,
  street address and number, and with Cal.com attached (pre-release and live) their email;
- whether the company does that trade (`services_offered`, functions/trades.py): a trade it
  doesn't do books nothing and goes to a message;
- the urgency (functions/urgent.py): emergency and priority visits can be today;
- which arrival window to offer: two-hour windows at fixed starts, an hour's notice today,
  up to two weeks ahead, the caller's day and time of day, one offer at a time; with Cal.com
  attached (pre-release and live), only the windows it has free at their start;
- the fee the booked line states, only when `policy_callout_fee` / `policy_estimate_fee` are set;
- the yes-or-no question, which names the action and the window and reads back any number
  the caller gave.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    confirm,
    connectors_calendar,
    dates,
    idnv,
    trades,
    urgent,
)

# --- Booking rules (the mock diary; TEMPLATE: the dispatch system replaces these) ---
WEEKDAY_WINDOWS = [8, 10, 12, 14]  # window start hours, Monday to Friday
SATURDAY_WINDOWS = [8, 10]  # and none on Sundays
WINDOW_HOURS = 2
MIN_LEAD_HOURS_TODAY = 1
MAX_DAYS_AHEAD = 14
MAX_UNCLEAR_PHONE = 3
MAX_UNCLEAR_EMAIL = 3
MAX_UNCLEAR_VISIT_TYPE = 3
NO_EMAIL = "none"
# The format check only: the model spells the address (update_contact's email parameter).
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)

READBACK_KEY = "booking"
NEEDS = ("no_heat", "no_cooling", "no_hot_water", "repair", "estimate")
# The trade a need belongs to when the caller doesn't say.
NEED_TRADE = {"no_heat": "hvac", "no_cooling": "hvac", "no_hot_water": "plumbing"}
# This call books only the three trades; whether the company does other work is the website's.
OTHER_WORK = (
    "This call can only book heating and cooling, plumbing or electrical visits. Tell the caller "
    "plainly that you can't book that kind of work on this call. Whether we do it comes only "
    "from the knowledge base: if it doesn't say, don't say we do or don't."
)
DIARY_DOWN = (
    "I'm sorry, I can't check our diary just now. Let me put you through to the office, one "
    "moment please."
)
ON_YES = "When the caller agrees (a yes or an 'okay'), call book_visit with caller_confirmed='true'."


@func_description("[UTIL] Visit rules and booking helpers, not callable directly")
def visits(conv: Conversation):
    return "Visit helpers module."


# --- The request -------------------------------------------------------------


def new_request() -> dict:
    return {
        "need": "",
        "trade": "",
        "problem": "",
        "temp_f": None,
        "at_risk": None,
        "zip": "",
        "zip_ok": None,
        "name": "",
        "address": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "preferred_day": "",
        "time_of_day": "any",
        "from_hour": None,  # the earliest window start the caller asked for ('around 10')
        "offer": None,
        "booked": None,
        "urgent_reported": False,
        "diary_down": False,
        "email": "",
        "email_unclear": 0,
        "no_email": False,
        "email_needed": False,
        # Cal.com event types to choose from (several visible, no calcom_event_type_id) and the
        # one chosen, as {"id", "title", "minutes"}.
        "visit_types": [],
        "visit_type": None,
        "visit_type_unclear": 0,
    }


def request(conv) -> dict:
    """The visit request. `email_needed`: Cal.com books this call, so the caller's email is
    asked for (its confirmation goes there); never on test calls or without Cal.com."""
    req = conv.state.visit_request
    req = {**new_request(), **req} if isinstance(req, dict) else new_request()
    req["email_needed"] = api_client.calendar_attached(conv)
    return req


def save(conv, req: dict) -> None:
    conv.state.visit_request = req


def urgency(req: dict) -> str:
    return urgent.decide(req["need"], req["temp_f"], req["at_risk"])


def is_estimate(req: dict) -> bool:
    return req["need"] == "estimate"


def policy(conv, name: str) -> str:
    """A policy_* attribute, or "" when blank (a blank policy is never spoken)."""
    value = dates.attr(conv, name)
    return "" if dates.blank(value) else value


def zip_prefixes(conv) -> tuple[str, ...]:
    """ZIP codes or prefixes from `policy_service_area` ('640, 641, 66210'); empty when
    blank, and then every ZIP code is covered."""
    return tuple(re.findall(r"\d{3,5}", policy(conv, "policy_service_area")))


def zip_in_area(conv, zip_code) -> tuple[bool, str]:
    digits = "".join(ch for ch in str(zip_code or "") if ch.isdigit())
    prefixes = zip_prefixes(conv)
    covered = not prefixes or digits.startswith(prefixes)
    return len(digits) == 5 and covered, digits


TEMP_UNKNOWN = "unknown"
TEMP_RANGE = (-40, 130)


def take_temp(req: dict, value) -> str:
    """Store the indoor temperature the model passed: whole degrees Fahrenheit ('62'), or
    'unknown' when the caller doesn't know. Returns what to do for any other value, ""
    otherwise; an empty value changes nothing."""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    if text == TEMP_UNKNOWN:
        req["temp_f"] = TEMP_UNKNOWN
        return ""
    try:
        temp = int(text)
    except ValueError:
        temp = None
    if temp is None or not TEMP_RANGE[0] <= temp <= TEMP_RANGE[1]:
        return (
            "indoor_temp_f must be whole degrees Fahrenheit as digits (e.g. '62'), or 'unknown' "
            "if the caller doesn't know. Ask roughly how warm or cold it is inside if it isn't "
            "clear, then call again."
        )
    req["temp_f"] = temp
    return ""


def missing(req: dict) -> str:
    """The next thing to ask for, or "" when a window can be offered."""
    if not req["need"]:
        return "what's wrong or what visit they'd like"
    if not req["trade"]:
        return "what kind of work it is: heating and cooling, plumbing or electrical"
    if req["need"] in ("no_heat", "no_cooling"):
        if req["temp_f"] is None:
            return (
                "roughly how warm or cold it is inside the house (the room temperature, not the "
                "air from the vents)"
            )
        if req["at_risk"] is None:
            return "whether a baby, someone 65 or older, or someone unwell is at home"
    if not req["zip"]:
        return "the ZIP code of the home"
    if not req["name"]:
        return "their name"
    if not req["address"]:
        return "the street address of the home"
    if not req["phone"]:
        return "the best number to reach them"
    if req["email_needed"] and not req["email"]:
        return "their email address, for the booking confirmation"
    if req["visit_types"] and not req["visit_type"]:
        return (
            f"which kind of visit they'd like: {say_visit_types(req['visit_types'])} (then call "
            "update_visit_request with visit_type)"
        )
    return ""


# --- Windows -----------------------------------------------------------------


def windows_for_day(day: date) -> list[int]:
    if day.weekday() == 6:
        return []
    if day.weekday() == 5:
        return list(SATURDAY_WINDOWS)
    return list(WEEKDAY_WINDOWS)


def can_be_today(req: dict) -> bool:
    return urgency(req) in ("emergency", "priority")


def open_windows(conv, req: dict) -> list[tuple[str, int]]:
    """Every window that can be offered, soonest first, as (YYYY-MM-DD, start hour)."""
    now = dates.now(conv)
    today = now.date()
    earliest_today = now.hour + now.minute / 60 + MIN_LEAD_HOURS_TODAY
    out = []
    for i in range(0 if can_be_today(req) else 1, MAX_DAYS_AHEAD + 1):
        day = today + timedelta(days=i)
        for h in windows_for_day(day):
            if i == 0 and h < earliest_today:
                continue
            out.append((day.isoformat(), h))
    return out


def _fits(window, day: str, part: str) -> bool:
    if day and window[0] != day:
        return False
    if part == "evening":
        return False  # the last window starts at 2pm
    if part == "morning" and window[1] >= 12:
        return False
    if part == "afternoon" and window[1] < 12:
        return False
    return True


def _from(window, day: str, from_hour) -> bool:
    """Open at or after the time the caller asked for: a window that contains it ('around 11'
    is the 10-12 window) or starts later, on their day (any day when none was named); later
    days are all fine."""
    if from_hour is None or (day and window[0] != day):
        return True
    return window[1] + WINDOW_HOURS > from_hour


def find_window(
    conv, req: dict, after: dict | None = None, before: dict | None = None
) -> tuple[dict | None, str]:
    """The window to offer and a note on any rule that changed the request. `after` is the
    window the caller turned down: offer the next one after it. `before` is the window they
    want to be earlier than: offer the first one that day before it."""
    windows = open_windows(conv, req)
    if windows:
        first, last = (
            date.fromisoformat(windows[0][0]),
            date.fromisoformat(windows[-1][0]),
        )
        # raises CalendarError
        free = api_client.free_window_starts(conv, first, last, visit_type_id(req))
        if free is not None:
            windows = [w for w in windows if w in free]
    if after:
        windows = [w for w in windows if w > (after["date"], int(after["start"][:2]))]
    if before:
        windows = [
            w
            for w in windows
            if w[0] == before["date"] and w[1] < int(before["start"][:2])
        ]
    if req["booked"]:
        # A change: never the window they already have.
        windows = [
            w
            for w in windows
            if w != (req["booked"]["date"], int(req["booked"]["start"][:2]))
        ]
    if not windows:
        return None, ""
    day, part, frm = req["preferred_day"], req["time_of_day"], req["from_hour"]
    exact = [w for w in windows if _fits(w, day, part) and _from(w, day, frm)]
    note = ""
    if exact:
        chosen = exact[0]
    else:
        later = [
            w
            for w in windows
            if (not day or w[0] >= day) and _fits(w, "", part) and _from(w, day, frm)
        ]
        chosen = (later or [w for w in windows if not day or w[0] >= day] or windows)[0]
        wanted = date.fromisoformat(day) if day else None
        if wanted and wanted < date.fromisoformat(windows[0][0]) and not after:
            note = (
                "That day isn't available for this kind of visit; say briefly that this is the "
                "earliest."
            )
        elif wanted and wanted.weekday() == 6:
            note = "There's no window open that day; say so briefly and offer this instead."
        elif wanted and (wanted - dates.today(conv)).days > MAX_DAYS_AHEAD:
            note = (
                "You can book up to two weeks ahead on this call; say so briefly and offer this "
                "instead."
            )
        elif day or part != "any" or frm is not None:
            note = "Nothing is open then; say briefly that this is the nearest."
    return {"date": chosen[0], "start": f"{chosen[1]:02d}:00"}, note


def _said_hour(hour: float) -> str:
    h, m = int(hour), round((hour % 1) * 60)
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''}{'am' if h < 12 else 'pm'}"


def say_day(conv, day: date) -> str:
    """'tomorrow, Thursday, October 15th'; 'today, ...' for today."""
    said = dates.say_date(conv, day)
    ahead = (day - dates.today(conv)).days
    return {0: f"today, {said}", 1: f"tomorrow, {said}"}.get(ahead, said)


def say_window(conv, offer: dict) -> str:
    """'tomorrow, Thursday, October 15th, between 8 and 10am'."""
    start = int(offer["start"][:2])
    end = start + WINDOW_HOURS
    s, e = start % 12 or 12, end % 12 or 12
    if (start < 12) == (end < 12):
        span = f"between {s} and {e}{'am' if end < 12 else 'pm'}"
    else:
        span = f"between {s}am and {e}pm"
    return f"{say_day(conv, date.fromisoformat(offer['date']))}, {span}"


# --- What the caller hears ---------------------------------------------------


def visit_words(req: dict) -> str:
    """'a plumbing repair visit', 'an electrical estimate', 'a repair visit'."""
    trade = trades.WORDS.get(req["trade"], "")
    kind = "estimate" if is_estimate(req) else "repair visit"
    words = f"{trade} {kind}" if trade else kind
    return f"{'an' if words[0] in 'aeiou' else 'a'} {words}"


def _contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


def say_visit_type(option: dict) -> str:
    """'a 30 min meeting', with its length added when the title doesn't give it."""
    title = option["title"] or "visit"
    minutes = option.get("minutes")
    if minutes and str(minutes) not in title:
        title = f"{title} ({minutes} minutes)"
    return f"{'an' if title[0].lower() in 'aeiou' else 'a'} {title}"


def say_visit_types(options: list[dict]) -> str:
    """'a 15 min meeting or a 30 min meeting'."""
    said = [say_visit_type(o) for o in options]
    return said[0] if len(said) == 1 else f"{', '.join(said[:-1])} or {said[-1]}"


def take_visit_type(req: dict, value) -> str:
    """Store the visit type the caller chose, from the title the model passed (as the caller
    said it; matched case-insensitively against the titles, or by its length in minutes).
    Returns a retry line when it matches none or several, "" otherwise; ignored when there is
    nothing to choose."""
    text = " ".join(str(value or "").lower().split())
    options = req["visit_types"]
    if not options or not text or dates.blank(text):
        return ""
    found = [o for o in options if o["title"].lower() == text]
    if not found:
        found = [
            o for o in options if o["title"].lower() and o["title"].lower() in text
        ]
    if not found:
        numbers = set(re.findall(r"\d+", text))
        found = [
            o for o in options if o.get("minutes") and str(o["minutes"]) in numbers
        ]
    if len(found) == 1:
        req["visit_type"], req["offer"] = found[0], None
        return ""
    req["visit_type_unclear"] += 1
    return (
        f"NOT ONE OF THE OPTIONS (attempt {req['visit_type_unclear']} of "
        f"{MAX_UNCLEAR_VISIT_TYPE}): ask which they'd like: {say_visit_types(options)}. Then "
        "call update_visit_request with visit_type set to the one they choose."
    )


def visit_type_not_captured(req: dict) -> bool:
    return not req["visit_type"] and req["visit_type_unclear"] >= MAX_UNCLEAR_VISIT_TYPE


def visit_type_id(req: dict) -> int | None:
    return req["visit_type"]["id"] if req["visit_type"] else None


def say_email(address: str) -> str:
    """'sam.rivera@gmail.com' as said: 'sam dot rivera at gmail dot com', never letter by
    letter."""
    words = {
        "@": " at ",
        ".": " dot ",
        "_": " underscore ",
        "-": " dash ",
        "+": " plus ",
    }
    return "".join(words.get(ch, ch) for ch in address).strip()


def fields(conv, req: dict) -> list[tuple[str, str]]:
    """What the caller says yes to. The question names the visit, the window and any number
    the caller gave; the name and address are read back only when they change."""
    return [
        ("visit", visit_words(req)),
        ("when", say_window(conv, req["offer"]) if req["offer"] else ""),
        ("number", _contact(req)),
        (
            "email",
            say_email(req["email"]) if req["email_needed"] and req["email"] else "",
        ),
        ("visit type", say_visit_type(req["visit_type"]) if req["visit_type"] else ""),
        ("name", req["name"]),
        ("address", req["address"]),
    ]


def question(conv, req: dict, with_number: bool = True, with_email: bool = True) -> str:
    """'Shall I book a plumbing repair visit for tomorrow, Thursday, October 15th, between 8
    and 10am, on three one five, nine nine six, nine two two zero', then with Cal.com ', with the
    confirmation to sam dot rivera at gmail dot com'."""
    when = say_window(conv, req["offer"])
    if req["booked"]:
        q = f"Shall I move your {visit_words(req).split(' ', 1)[1]} to {when}"
    else:
        what = visit_words(req)
        if req["visit_type"]:
            what = f"{what}, as {say_visit_type(req['visit_type'])},"
        q = f"Shall I book {what} for {when}"
    contact = _contact(req) if with_number else ""
    q = f"{q}, on {contact}" if contact else q
    email = (
        say_email(req["email"])
        if with_email and req["email_needed"] and req["email"]
        else ""
    )
    return f"{q}, with the confirmation to {email}" if email else q


def fee_line(conv, req: dict) -> str:
    """The fee the booked line states, only from a filled policy attribute; "" when blank."""
    if is_estimate(req):
        fee = policy(conv, "policy_estimate_fee")
        if not fee:
            return ""
        free = fee.strip().lower() in ("$0", "0", "free", "$0.00")
        return "The estimate is free." if free else f"The estimate is {fee}."
    fee = policy(conv, "policy_callout_fee")
    return f"The call-out fee is {fee}." if fee else ""


def say_reference(ref: str) -> str:
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    letters, _, digits = ref.partition("-")
    return f"{' '.join(letters)}, {' '.join(words[int(d)] for d in digits)}"


def request_state(conv) -> str:
    req = request(conv)
    gap = missing(req)
    if req["booked"] and not req["offer"]:
        nxt = (
            "Booked. Ask if there's anything else. A different day, time or window (even later "
            "the same day): call start_booking, then find_visit_window with it."
        )
    elif req["trade"] == "other":
        nxt = "That kind of work can't be booked on this call: book nothing; offer a message."
    elif req["trade"] and not trades.offered(conv, req["trade"]):
        nxt = "We don't do that kind of work: book nothing; offer to take a message."
    elif req["zip_ok"] is False:
        nxt = "The ZIP code is outside the service area: book nothing."
    elif gap:
        nxt = f"Ask for {gap}."
    elif req["offer"]:
        nxt = (
            "Wait for the answer to the booking question. A yes or an 'okay' is agreement. 'Hmm' "
            "or a question back: call book_visit with caller_confirmed='false' and ask the question it gives."
        )
    else:
        nxt = "Call find_visit_window to get a window to offer."
    temp = req["temp_f"]
    lines = [
        "Task: book a visit" + (" (rebooking)" if req["booked"] else ""),
        "Visit: " + (visit_words(req) if req["need"] else "not given"),
        "Trade: " + (trades.WORDS.get(req["trade"], req["trade"]) or "not given"),
        "Problem: " + (req["problem"] or "not given"),
        "Indoor temperature: " + (f"{temp}F" if isinstance(temp, int) else temp)
        if req["need"] in ("no_heat", "no_cooling") and temp is not None
        else "",
        "Urgency: " + urgency(req) if urgency(req) else "",
        "ZIP: " + (req["zip"] or "not given"),
        "Name: " + (req["name"] or "not given"),
        "Address: " + (req["address"] or "not given"),
        "Number: "
        + (
            "the number they're calling from"
            if req["phone_from_caller_id"]
            else (_contact(req) or "not given")
        ),
        "Email: " + (say_email(req["email"]) or "not given")
        if req["email_needed"]
        else "",
        "When suits: "
        + (req["preferred_day"] or "soonest")
        + f", {req['time_of_day']}"
        + (
            f", from {_said_hour(req['from_hour'])}"
            if req["from_hour"] is not None
            else ""
        ),
        "Offered: "
        + (say_window(conv, req["offer"]) if req["offer"] else "nothing yet"),
        "Booked: " + (f"{req['booked']['ref']}" if req["booked"] else "no"),
    ]
    return confirm.call_state(lines, nxt)


# --- The shared next step ----------------------------------------------------


def diary_down(conv, req: dict, said: str = ""):
    """Cal.com couldn't say which windows are free: book nothing and put the caller through.
    `said` is a line the caller must hear first (the urgent flag)."""
    req["offer"], req["diary_down"] = None, True
    save(conv, req)
    from functions.handoff import transfer

    result = transfer(conv, "API_ERROR", f"{said} {DIARY_DOWN}" if said else DIARY_DOWN)
    if isinstance(result, str) and said:
        result = f'Say "{said}" Then: {result}'
    return result


def offer_next(
    conv,
    req: dict,
    new_window: bool = False,
    after: dict | None = None,
    before: dict | None = None,
    said: str = "",
):
    """Save the request, then ask for what's missing, or offer a window as the booking
    question. `new_window` finds a fresh window (the caller changed or turned down the day).
    When Cal.com can't be checked it returns the transfer (diary_down), not a string to
    build on; `said` is a line the caller hears first then."""
    req["diary_down"] = False
    if req["trade"] == "other":
        req["offer"] = None
        save(conv, req)
        conv.write_metric("TRADE_NOT_OFFERED", req["trade"])
        return (
            f"CAN'T BOOK: {OTHER_WORK} Book nothing, and offer to take a message for the office "
            "(call start_message with topic 'other' if they want one). If they meant heating and "
            f"cooling, plumbing or electrical work, call update_visit_request with it.\n\n"
            f"{request_state(conv)}"
        )
    if req["trade"] and not trades.offered(conv, req["trade"]):
        req["offer"] = None
        save(conv, req)
        conv.write_metric("TRADE_NOT_OFFERED", req["trade"])
        return (
            f"NOT OFFERED: we don't do {trades.WORDS.get(req['trade'], 'that kind of')} work. Tell the caller plainly, "
            "book nothing, and offer to take a message for the office (call start_message with "
            "topic 'other' if they want one). If they meant a different kind of work, call "
            f"update_visit_request with it.\n\n{request_state(conv)}"
        )
    if req["zip_ok"] is False:
        save(conv, req)
        return (
            f"ZIP {req['zip']} is outside our service area. Tell the caller plainly that we don't "
            "cover that ZIP code, book nothing, and ask if there's anything else you can help "
            "with. Don't ask for another ZIP code; if they give one, call update_visit_request "
            f"with it.\n\n{request_state(conv)}"
        )
    gap = missing(req)
    if (
        not gap
        and req["email_needed"]
        and not req["visit_type"]
        and not req["visit_types"]
    ):
        try:
            req["visit_types"] = api_client.event_type_choices(conv)  # once per call
        except connectors_calendar.CalendarError:
            return diary_down(conv, req, said)
        gap = missing(req)
    if gap:
        save(conv, req)
        return (
            f"Saved. Still needed: {gap}. If the caller has already said it, call the matching "
            f"tool with it now; otherwise ask for it.\n\n{request_state(conv)}"
        )
    note = ""
    if new_window or not req["offer"]:
        try:
            offer, note = find_window(conv, req, after, before)
        except connectors_calendar.CalendarError:
            return diary_down(conv, req, said)
        if offer is None and before:
            save(conv, req)
            return (
                "Nothing earlier is open that day. Say so briefly and ask if the window already "
                f"offered or booked still suits, or another day.\n\n{request_state(conv)}"
            )
        if offer is None:
            req["offer"] = None
            save(conv, req)
            return (
                "There are no open windows in the next two weeks. Say so, and offer to take a "
                "message for the office (call start_message if they want one). Book nothing."
                f"\n\n{request_state(conv)}"
            )
        req["offer"] = offer
    save(conv, req)
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, req))
    also = "; ".join(
        f"the {k}: {v}" for k, v in changed.items() if k in ("name", "address")
    )
    # After a change, the number is read back again only if it is what changed.
    with_number = mode == "full" or "number" in changed
    with_email = mode == "full" or "email" in changed
    ask = confirm.ask_yes_no(
        question(conv, req, with_number, with_email),
        also if mode == "changes" else "",
        note,
    )
    return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{request_state(conv)}"


def take_when(
    conv, req: dict, preferred_date, time_of_day="", earliest="", start_from=""
) -> str:
    """Save when the caller would like the visit, from the model's structured values: an ISO
    date, a time-of-day enum, earliest='true' for the soonest window, and an HH:MM the window
    should start at or after, or 'later' for after the window offered or booked. Returns what to
    do for a value that isn't usable, "" otherwise. Empty values change nothing, except that a
    new day, a new part of the day or the soonest clears the start time."""
    soonest = str(earliest or "").strip().lower()
    if soonest not in ("", "true", "false"):
        return "earliest must be 'true' or 'false'. Call again."
    part = str(time_of_day or "").strip().lower()
    if part and dates.time_of_day(part) is None:
        return (
            f"time_of_day must be one of {', '.join(dates.TIMES_OF_DAY)}. Ask the caller which "
            "suits if it isn't clear, then call again."
        )
    start, later_than = None, None
    if str(start_from or "").strip().lower() == "later":
        later_than = req["offer"] or req["booked"]
        if not later_than:
            return (
                "There's no window yet to be later than. Ask what day and time suit, then "
                "call again."
            )
    elif not dates.blank(start_from):
        start = dates.hhmm(start_from)
        if start is None:
            return dates.NOT_A_TIME
    day = None
    if soonest != "true" and not dates.blank(preferred_date):
        day, error = dates.check_day(conv, preferred_date)
        if error:
            return error
    if soonest == "true":
        req["preferred_day"], req["from_hour"] = "", None
    elif day:
        if day.isoformat() != req["preferred_day"] and start is None:
            req["from_hour"] = None
        req["preferred_day"] = day.isoformat()
    if part:
        # A start time from an earlier turn would rule out every window of a new part of day.
        if part != req["time_of_day"] and start is None:
            req["from_hour"] = None
        req["time_of_day"] = part
    if later_than:
        req["preferred_day"] = day.isoformat() if day else later_than["date"]
        req["from_hour"] = float(int(later_than["start"][:2]) + WINDOW_HOURS)
    if start is not None:
        req["from_hour"] = start.hour + start.minute / 60
    return ""


def take_phone(conv, req: dict, phone_number) -> str:
    """Store a number the caller gave. Returns a retry line ('attempt N of M') for an
    unusable number, "" otherwise; the caller's own number is used when they give none."""
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if idnv.is_valid_phone(digits):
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


def take_email(req: dict, email) -> str:
    """Store the email the model passed, written as an address. 'none' when the caller has or
    gives none. Returns a retry line ('attempt N of M') when it isn't an address, "" otherwise;
    an empty value changes nothing. The model does the spelling; this only checks the format."""
    text = re.sub(r"\s+", "", str(email or "")).strip(".,").lower()
    if text == NO_EMAIL:
        req["no_email"] = True
        return ""
    if dates.blank(text):
        return ""
    if _EMAIL.match(text):
        req["email"], req["no_email"] = text, False
        return ""
    req["email_unclear"] += 1
    return (
        f"NOT A FULL EMAIL ADDRESS (attempt {req['email_unclear']} of {MAX_UNCLEAR_EMAIL}): ask "
        "them to spell it, the part before the @ first. Then call update_contact again with it "
        "written as an address, even if it's the same."
    )


def email_not_captured(req: dict) -> bool:
    """Cal.com needs an email and this call won't get one: book nothing."""
    return (
        req["email_needed"]
        and not req["email"]
        and (req["no_email"] or req["email_unclear"] >= MAX_UNCLEAR_EMAIL)
    )
