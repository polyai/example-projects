"""A new-business quote request: what the tools need, in what order, and what happens once it's
complete. Shared by start_quote and the Quote Request tools.

The order: the line of insurance, one question about what prompted the call, the state (only
when the agency lists the states it's licensed in), when their current policy renews (not for
life cover), then the name and best number as one question, then permission for a licensed
agent to call or text. Then, while the office is open (the `opening_hours` attribute), the
caller is put through to a licensed agent with a summary; otherwise, or when they'd rather be
called later, one callback time is offered and booked when they agree.

Nothing here gives a price, says the caller is eligible or approved, or binds cover: only a
licensed agent quotes.
"""

from datetime import datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, hours, idnv, policy

READBACK_KEY = "callback"
MAX_UNCLEAR_PHONE = 3
MAX_REJECTED_TIMES = 3
NOTE = "Never give a price, and never say they're eligible, approved or covered."
ON_YES = (
    "When they agree (a yes, or 'okay' or 'sure' in answer), call book_callback with "
    "caller_confirmed='true'."
)
CLOSED_LINE = "Our licensed agents aren't in right now, but I can book one to call you."
NO_RENEWAL = ("life",)
# Callbacks: on the hour or half hour, inside the office hours (hours.DEFAULT_CALLBACK_HOURS
# when they're blank) and 8am-8pm, at least 30 minutes ahead, up to policy_callback_days_ahead
# days.
CALLER_WINDOW = (8 * 60, 20 * 60)
CALLBACK_LEAD_MINUTES = 30
TOOL = {
    "line": "update_quote",
    "need": "update_quote",
    "state": "update_quote",
    "renewal": "update_quote",
    "contact": "update_contact",
    "name": "update_contact",
    "phone": "update_contact",
    "consent": "update_contact",
}


@func_description("[UTIL] Quote request helpers, not callable directly")
def quotes(conv: Conversation):
    return "Quote request helpers module."


def new_request() -> dict:
    return {
        "line": "",
        "need": "",
        "need_asked": False,
        "state": "",
        "renewal": "",
        "renewal_asked": False,
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "consent": None,
        "call_later": False,
        "closed_told": False,
        "preferred_day": "",
        "preferred_time": "",
        "offer": None,
        "rejected": 0,
        "booked": None,
        "transferred": False,
    }


def request(conv) -> dict:
    req = conv.state.quote_request
    return {**new_request(), **req} if isinstance(req, dict) else new_request()


def save(conv, req: dict) -> None:
    conv.state.quote_request = req


def clean(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if dates.blank(text) else text


def yes_no(value) -> bool | None:
    text = str(value or "").strip().lower()
    if text in ("true", "yes", "y"):
        return True
    if text in ("false", "no", "n"):
        return False
    return None


def label(req: dict) -> str:
    return policy.LINES.get(req["line"], "insurance")


def agents_working(conv) -> bool:
    return not conv.state.is_ooh and hours.is_open_at(conv, dates.now(conv))


# --- Taking what the caller says -------------------------------------------------------------


def take_quote(conv, req: dict, line, need, state, renewal) -> None:
    """Store the quote details the caller gave; anything empty is left as it was."""
    key = str(line or "").strip().lower()
    if key in policy.LINES:
        req["line"] = key
    if clean(need):
        req["need"], req["need_asked"] = clean(need), True
    code = policy.normalise_state(state)
    if code:
        req["state"] = code
    said = " ".join(str(renewal or "").split())
    if said.lower() == "none":
        req["renewal"], req["renewal_asked"] = "none", True
    elif clean(said):
        req["renewal"], req["renewal_asked"] = said, True


def take_contact(conv, req: dict, name, phone_number, consent, call_later) -> str:
    """Store the name, number, permission and callback wish. Returns the retry line ('attempt N
    of M') for an unusable number, "" otherwise. The calling number is used when they give
    none; it is never read out."""
    n = clean(name)
    if n:
        req["name"] = " ".join(w.capitalize() if w.islower() else w for w in n.split())
    ok = yes_no(consent)
    if ok is not None:
        req["consent"] = ok
    if yes_no(call_later):
        req["call_later"] = True
    retry = ""
    if clean(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if idnv.is_valid_phone(digits):
            if digits != req["phone"]:
                req["phone"], req["phone_from_caller_id"] = digits, False
        else:
            req["phone_unclear"] += 1
            retry = (
                f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask "
                "for the full number, starting with the area code. Then call update_contact "
                "again with whatever they say, even if it's the same."
            )
    calling = conv.state.caller_phone or ""  # the caller ID, read by idnv.read_phone
    if not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_from_caller_id"] = calling, True
    return retry


def take_when(conv, req: dict, day, time_of_day, at_time) -> str:
    """Save the callback day and time the model passed: an ISO date (empty for the earliest),
    a time-of-day enum, and an exact HH:MM. Returns what to do for a value that isn't usable,
    "" otherwise."""
    part = str(time_of_day or "").strip().lower()
    if part and dates.time_of_day(part) is None:
        return (
            f"time_of_day must be one of {', '.join(dates.TIMES_OF_DAY)}. Ask the caller if it "
            "isn't clear."
        )
    exact = None
    if not dates.blank(at_time):
        exact = dates.hhmm(at_time)
        if exact is None:
            return dates.NOT_A_TIME
    found = None
    if not dates.blank(day):
        found, error = dates.check_day(conv, day)
        if error:
            return error
    req["preferred_day"] = found.isoformat() if found else ""
    if exact:
        req["preferred_time"] = exact.strftime("%H:%M")
    else:
        req["preferred_time"] = "" if part in ("", "any") else part
    return ""


# --- What's next ------------------------------------------------------------------------------


def missing(conv, req: dict) -> str:
    """The next thing the tools need, as a key of TOOL, or ""."""
    if not req["line"]:
        return "line"
    if blocked(conv, req):
        return ""
    if not req["need_asked"]:
        return "need"
    if policy.licensed_states(conv) and not req["state"]:
        return "state"
    if blocked(conv, req):
        return ""
    if req["line"] not in NO_RENEWAL and not req["renewal_asked"]:
        return "renewal"
    if not req["name"] and not req["phone"]:
        return "contact"
    if not req["name"]:
        return "name"
    if not req["phone"]:
        return "phone"
    if req["consent"] is None:
        return "consent"
    return ""


def contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


def ask_for(req: dict, gap: str) -> str:
    if gap == "line":
        return "what kind of insurance they'd like a quote for"
    if gap == "need":
        return "what prompted the call or what the cover is for; acknowledge it in a few words"
    if gap == "state":
        return "which state they live in (never guess it from the area code)"
    if gap == "renewal":
        return "when their current policy renews, or whether they don't have one"
    if gap == "contact":
        return "their name and the best number to reach them, as one question"
    if gap == "name":
        return "their name"
    if gap == "phone":
        return "the best number to reach them"
    number = contact(req)
    on = f"on {number}" if number else "at the number they're calling from"
    return (
        f"permission, in these words: 'May a licensed agent call or text you {on}?' Pass the "
        "answer as consent_to_contact"
    )


def blocked(conv, req: dict) -> str:
    """Why nothing can be booked or transferred, as what to say; "" when we can help."""
    if req["line"] and not policy.quotes_line(conv, req["line"]):
        offered = policy.say_lines_quoted(conv)
        return (
            f"We don't quote {label(req)} by phone. Say so plainly and kindly"
            + (f", and that we quote {offered}" if offered else "")
            + ". If they'd like, offer to take a message for our team (start_message, topic "
            f"'other'). Don't connect them or book a callback. {NOTE}"
        )
    licensed = policy.licensed_states(conv)
    if req["state"] and licensed and req["state"] not in licensed:
        state = policy.state_name(req["state"])
        names = policy.say_list([policy.state_name(s) for s in licensed])
        return (
            f"We can't help: we're only licensed in {names}, not {state}. Say so plainly and "
            f"kindly. The only thing you may offer is that the {state} department of insurance "
            "can point them to licensed agents there. Don't connect them or book a callback. "
            f"Then ask if there's anything else. {NOTE}"
        )
    return ""


def wants_callback(conv, req: dict) -> bool:
    return req["call_later"] or not agents_working(conv)


# --- Callback times -------------------------------------------------------------------------


def slot_ok(conv, moment: datetime, taken: set[str]) -> bool:
    """A callback start (agency local time) that can be booked."""
    minute = moment.hour * 60 + moment.minute
    now = dates.now(conv)
    return (
        moment.minute in (0, 30)
        and hours.callback_open_at(conv, moment)
        and CALLER_WINDOW[0] <= minute < CALLER_WINDOW[1]
        and moment >= now + timedelta(minutes=CALLBACK_LEAD_MINUTES)
        and moment <= now + timedelta(days=policy.callback_days_ahead(conv))
        and moment.strftime("%Y-%m-%d %H:%M") not in taken
    )


def callback_slots(conv, taken: set[str]) -> list[datetime]:
    now = dates.now(conv)
    t = (now + timedelta(minutes=CALLBACK_LEAD_MINUTES)).replace(
        second=0, microsecond=0
    )
    if t.minute not in (0, 30):
        t = (
            t.replace(minute=30)
            if t.minute < 30
            else t.replace(minute=0) + timedelta(hours=1)
        )
    out = []
    end = now + timedelta(days=policy.callback_days_ahead(conv))
    while t <= end:
        if slot_ok(conv, t, taken):
            out.append(t)
        t += timedelta(minutes=30)
    return out


def _part_of_day(moment: datetime) -> str:
    return (
        "morning"
        if moment.hour < 12
        else ("afternoon" if moment.hour < 17 else "evening")
    )


def find_callback(conv, day: str, time_of_day: str, taken: set[str], after: str = ""):
    """(slot, note): the slot to offer and a note when it isn't what they asked for."""
    slots = callback_slots(conv, taken)
    if after:
        slots = [s for s in slots if s.strftime("%Y-%m-%d %H:%M") > after]
    if not slots:
        return None, ""

    def fits(s: datetime) -> bool:
        if day and s.date().isoformat() != day:
            return False
        if time_of_day in ("morning", "afternoon", "evening"):
            return _part_of_day(s) == time_of_day
        if ":" in time_of_day:
            return s.strftime("%H:%M") >= time_of_day
        return True

    exact = [s for s in slots if fits(s)]
    if exact:
        return exact[0], ""
    if not day and not time_of_day:
        return slots[0], ""
    later = [s for s in slots if not day or s.date().isoformat() >= day]
    return (later or slots)[
        0
    ], "Nothing is free then; say briefly that this is the nearest."


def say_slot(conv, moment: datetime) -> str:
    """'tomorrow, Thursday, October 22nd at 10am'."""
    today = dates.today(conv)
    day = moment.date()
    text = dates.say_date(conv, day)
    if day == today:
        text = f"today, {text}"
    elif day == today + timedelta(days=1):
        text = f"tomorrow, {text}"
    return f"{text} at {hours.say_time(moment.hour * 60 + moment.minute)}"


def offer_time(req: dict) -> datetime | None:
    return datetime.fromisoformat(req["offer"]) if req["offer"] else None


def say_offer(conv, req: dict) -> str:
    moment = offer_time(req)
    return say_slot(conv, moment) if moment else ""


def fields(conv, req: dict) -> list[tuple[str, str]]:
    return [
        ("when", say_offer(conv, req)),
        ("number", contact(req)),
        ("cover", label(req)),
        ("name", req["name"]),
    ]


def question(conv, req: dict, with_number: bool = True) -> str:
    """'Shall I book a licensed agent to call you tomorrow, Thursday, October 22nd at 10am about
    your car insurance, on six one four, five five five, zero one four two'."""
    q = f"Shall I book a licensed agent to call you {say_offer(conv, req)} about your {label(req)}"
    number = contact(req) if with_number else ""
    return f"{q}, on {number}" if number else q


def find_offer(conv, req: dict, after: str = "") -> str:
    """Pick the callback time to offer. Returns a note when it isn't what they asked for, or
    "NONE" when there is no time in the window."""
    taken = api_client.booked_callbacks(conv)
    slot, note = find_callback(
        conv, req["preferred_day"], req["preferred_time"], taken, after
    )
    if slot is None:
        req["offer"] = None
        return "NONE"
    req["offer"] = slot.strftime("%Y-%m-%dT%H:%M")
    return note


# --- The CALL STATE block and the shared next step ----------------------------------------------


def request_state(conv) -> str:
    req = request(conv)
    number = (
        "the number they're calling from"
        if req["phone_from_caller_id"]
        else (contact(req) or "not given")
    )
    consent = {None: "not asked", True: "yes", False: "no"}[req["consent"]]
    renewal = req["renewal"] or ("not given" if req["renewal_asked"] else "not asked")
    lines = [
        "Task: a quote with a licensed agent",
        "Cover: " + (label(req) if req["line"] else "not given"),
        "What prompted it: "
        + (req["need"] or ("not given" if req["need_asked"] else "not asked")),
    ]
    if policy.licensed_states(conv):
        lines.append(
            "State: "
            + (policy.state_name(req["state"]) if req["state"] else "not given")
        )
    if req["line"] and req["line"] not in NO_RENEWAL:
        lines.append(
            "Current policy renews: "
            + ("no current policy" if renewal == "none" else renewal)
        )
    lines += [
        "Name: " + (req["name"] or "not given"),
        "Number: " + number,
        "May a licensed agent call or text: " + consent,
        "Wants a call later: " + ("yes" if req["call_later"] else "no"),
        "Callback offered: " + (say_offer(conv, req) or "nothing yet"),
        "Callback booked: " + ("yes" if req["booked"] else "no"),
    ]
    return confirm.call_state(lines, _next_line(conv, req))


def _next_line(conv, req: dict) -> str:
    if req["booked"] and not req["offer"]:
        return "The callback is booked. Ask if there's anything else."
    gap = missing(conv, req)
    if gap:
        return f"Ask for {ask_for(req, gap)}, then call {TOOL[gap]} with it."
    if blocked(conv, req):
        return "We can't help with this quote. Ask if there's anything else."
    if req["consent"] is False and wants_callback(conv, req):
        return "They don't want to be called, so book nothing. Ask if there's anything else."
    if not wants_callback(conv, req):
        return "Call connect_to_agent now, in this reply."
    if req["offer"]:
        return (
            "Wait for their answer to the callback question. A yes or an acknowledgement in "
            "answer is agreement: call book_callback with caller_confirmed='true'."
        )
    return "Call find_callback_time to get a time to offer."


def offer_next(
    conv, req: dict, new_time: bool = False, after: str = "", lead: str = ""
):
    """Save the request, then say what's blocking, ask for what's missing, connect, or offer a
    callback time as the booking question. `new_time` finds a fresh time. `lead` is a line to
    say first."""
    lead = f"{lead} " if lead else ""
    gap = missing(conv, req)
    if gap in ("need", "renewal"):
        # Asked once, by the tool: whatever the caller replies, the next question follows.
        req["need_asked" if gap == "need" else "renewal_asked"] = True
        save(conv, req)
        return (
            f"{lead}Saved. Ask once: {ask_for(req, gap)}. Whatever they reply, don't ask it again: "
            f"call update_quote with their answer.\n\n{request_state(conv)}"
        )
    stop = blocked(conv, req)
    if stop:
        req["offer"] = None
        save(conv, req)
        return f"{lead}{stop}\n\n{request_state(conv)}"
    if gap:
        save(conv, req)
        return (
            f"{lead}Saved. Still needed: {ask_for(req, gap)}. If the caller has already said it, "
            f"call {TOOL[gap]} with it now; otherwise ask for it.\n\n{request_state(conv)}"
        )
    closed_now = not agents_working(conv)
    spoken = ""
    if closed_now and not req["closed_told"]:
        req["closed_told"] = True
        spoken = CLOSED_LINE
        lead = f'{lead}Say first: "{CLOSED_LINE}" '
    if req["booked"] and not new_time:
        save(conv, req)
        return (
            f"{lead}The callback is already booked for "
            f"{say_slot(conv, datetime.fromisoformat(req['booked']['when']))}. If they want a "
            f"different time, call find_callback_time with it.\n\n{request_state(conv)}"
        )
    if not wants_callback(conv, req):
        save(conv, req)
        return (
            f"{lead}We can help, and the licensed agents are in. Call connect_to_agent now, in "
            "this same reply, to put them through. Don't ask whether they'd prefer now or later. "
            f"{NOTE}\n\n{request_state(conv)}"
        )
    if req["consent"] is False:
        req["offer"] = None
        save(conv, req)
        return (
            f"{lead}They haven't agreed to be called, so no callback can be booked. Don't push; "
            f"ask if there's anything else.\n\n{request_state(conv)}"
        )
    note = ""
    if new_time or not req["offer"]:
        note = find_offer(conv, req, after)
        if note == "NONE":
            save(conv, req)
            return (
                f"{lead}There are no callback times free soon. Apologise briefly, offer to take a "
                "message for our team instead (start_message, topic 'quote_follow_up'), and book "
                f"nothing.\n\n{request_state(conv)}"
            )
    save(conv, req)
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, req))
    with_number = mode == "full" or "number" in changed
    if note:
        spoken = f"{spoken} That time isn't free, I'm afraid.".strip()
    return confirm.ask(question(conv, req, with_number), ON_YES, spoken)


def summary(conv, req: dict) -> str:
    """The lead summary for the licensed agent (transfer and the CRM). Never said."""
    parts = [req["name"] or "Caller", label(req)]
    if req["state"]:
        parts.append(policy.state_name(req["state"]))
    text = ", ".join(parts) + "."
    if req["line"] not in NO_RENEWAL:
        r = req["renewal"]
        text += " Current policy renews: " + (
            "no current policy" if r == "none" else (r or "not given")
        )
        text += "."
    if req["need"]:
        text += f" Prompted by: {req['need'].rstrip('.')}."
    number = req["phone"]
    shown = (
        f"({number[:3]}) {number[3:6]}-{number[6:]}" if len(number) == 10 else number
    )
    text += f" Best number {shown or 'not given'}."
    text += f" Okay to call or text: {'yes' if req['consent'] else 'no'}."
    return text
