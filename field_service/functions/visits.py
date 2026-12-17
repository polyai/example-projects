"""Visit rules, spoken dates, availability, readbacks and the call-state block, shared by every
task flow.

The flows stay one prompt and a few tools each because the rules live here:
- the day the caller asked for: the model works out the date and passes it as YYYY-MM-DD
  (or 'earliest'); code never picks another date and reads no caller words. It checks the
  date is valid, today or later, and within the booking notice and horizon from policy, and
  reads it back with its weekday for the model to confirm with the caller;
- the open arrival windows around that day, shaped like the kitchen template: whether the time
  asked for is free (then that alone), else the nearest windows first, capped, for the model
  to offer one or two of;
- which upcoming visit the caller means;
- what the agent reads back: everything the first time, then only what changed
  (readback_text);
- the CALL STATE block every tool response ends with. On voice a step prompt is rendered once,
  when the step is entered, so state shown in the prompt would freeze; the latest tool response
  is always current.
"""

import re
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv, policy
from functions.clock import local_now

ASK_PROBLEM = "What's going on? What do you need the technician for?"
EARLIEST = "earliest"


@func_description("[UTIL] Visit rules and readback helpers, not callable directly")
def visits(conv: Conversation):
    return "Visit helpers module."


def today(conv) -> date:
    """The call's local date (start_function stores it as today_iso)."""
    try:
        return date.fromisoformat(conv.state.today_iso)
    except (TypeError, ValueError):
        return local_now(conv).date()


def words_now(conv) -> date:
    """The 'today' that dates are worded against."""
    return today(conv)


# --- Speaking dates and times ----------------------------------------------


def _ordinal(n: int) -> str:
    suffix = (
        "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"{n}{suffix}"


def say_day(iso: str, now: date) -> str:
    """'today', 'tomorrow', 'Friday the 6th' within two weeks, then 'Monday, November 23rd'.
    Never the year."""
    day = date.fromisoformat(iso)
    if day == now:
        return "today"
    if day == now + timedelta(days=1):
        return "tomorrow"
    if (day - now).days <= 14:
        return f"{day.strftime('%A')} the {_ordinal(day.day)}"
    return f"{day.strftime('%A')}, {day.strftime('%B')} {_ordinal(day.day)}"


def on_day(iso: str, now: date) -> str:
    """The day as it follows a verb: 'tomorrow', 'on Friday the 6th'."""
    said = say_day(iso, now)
    return said if said in ("today", "tomorrow") else f"on {said}"


def full_day(iso: str, now: date) -> str:
    """The earliest-window form: 'tomorrow, Tuesday the 3rd'."""
    day = date.fromisoformat(iso)
    said = say_day(iso, now)
    if said in ("today", "tomorrow"):
        return f"{said}, {day.strftime('%A')} the {_ordinal(day.day)}"
    return said


def short_day(iso: str, now: date) -> str:
    """The done-line form: 'tomorrow', 'Thursday' within the week, else 'Friday the 13th'."""
    day = date.fromisoformat(iso)
    if day == now + timedelta(days=1):
        return "tomorrow"
    if 0 < (day - now).days < 7:
        return day.strftime("%A")
    return say_day(iso, now)


def say_time(hhmm: str) -> str:
    """'9', 'noon', '1', '12:30'. No am or pm: the windows can't be confused."""
    hour, minute = (int(x) for x in hhmm.split(":"))
    if hour == 12 and minute == 0:
        return "noon"
    hour12 = hour % 12 or 12
    return f"{hour12}" if not minute else f"{hour12}:{minute:02d}"


def between(window: dict) -> str:
    return f"between {say_time(window['start'])} and {say_time(window['end'])}"


def part_of_day(window: dict) -> str:
    return "morning" if window["start"] < "12:00" else "afternoon"


def say_window(window: dict, now: date) -> str:
    """'tomorrow, between 9 and noon' / 'on Friday the 6th, between 1 and 4'."""
    return f"{on_day(window['date'], now)}, {between(window)}"


# --- Which day the caller means ---------------------------------------------


def parse_date(value: str) -> date | None:
    text = (value or "").strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def date_in_words(day: date) -> str:
    """'Tuesday 3 November': the date read back to the model with its weekday."""
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B')}"


def resolve_day(conv, preferred_date: str) -> tuple[str, date | None, str]:
    """What day the caller asked for: (mode, day, problem).

    The model passes the date it worked out as YYYY-MM-DD, 'earliest' when the caller has no
    day in mind, or blank when they haven't said. Code checks only that the date is valid and
    today or later (the booking notice and horizon are checked in lookup); it never picks
    another date. mode is "earliest", "today", "day" or "none" (nothing said yet, or a problem
    for the agent to sort out with the caller)."""
    now = today(conv)
    choice = str(preferred_date or "").strip()
    if not choice:
        return "none", None, ""
    if choice.lower() == EARLIEST:
        return "earliest", None, ""
    day = parse_date(choice) if len(choice) == 10 else None
    if not day:
        return (
            "none",
            None,
            f"NOT A DATE: {choice!r} isn't a YYYY-MM-DD date. Work out the date they mean and "
            "call again with it, or check with them if you can't tell.",
        )
    if day < now:
        return (
            "none",
            None,
            f"IN THE PAST: {date_in_words(day)} has already gone. Check which day they meant, "
            "then call again with it.",
        )
    if day == now:
        return "today", now, ""
    return "day", day, ""


# --- Availability ------------------------------------------------------------


def window_key(window: dict) -> tuple[str, str]:
    return (window["date"], window["start"])


def store_windows(conv, key: str, windows: list[dict]) -> None:
    store = dict(conv.state.looked_up) if isinstance(conv.state.looked_up, dict) else {}
    store[key] = [dict(w) for w in windows]
    conv.state.looked_up = store


def looked_up(conv, key: str) -> list[dict]:
    store = conv.state.looked_up if isinstance(conv.state.looked_up, dict) else {}
    return list(store.get(key) or [])


def parse_hhmm(value: str) -> str | None:
    """'13:00' as passed, or None: a time is 24-hour HH:MM, nothing else."""
    text = str(value or "").strip()
    if len(text) != 5 or text[2] != ":" or not (text[:2] + text[3:]).isdigit():
        return None
    if int(text[:2]) > 23 or int(text[3:]) > 59:
        return None
    return text


def window_problem(visit_date: str, window_start: str, find_tool: str) -> str:
    """Why a chosen window can't be read as passed, or "": the date is YYYY-MM-DD and the start
    is HH:MM exactly as the lookup listed it. Nothing is guessed from other forms."""
    if not (len(str(visit_date or "").strip()) == 10 and parse_date(visit_date)):
        return (
            f"NOT A DATE: visit_date {visit_date!r} isn't YYYY-MM-DD. Pass the date of the window "
            f"they chose exactly as {find_tool} listed it."
        )
    if not parse_hhmm(window_start):
        return (
            f"NOT A TIME: window_start {window_start!r} isn't 24-hour HH:MM. Pass the start of the "
            f"window they chose exactly as {find_tool} listed it (13:00, not 1pm)."
        )
    return ""


def chosen_window(conv, key: str, visit_date: str, window_start: str) -> dict | None:
    """The window the caller chose, if it was in the last lookup for `key`. The date and start
    must be exactly as listed (YYYY-MM-DD and HH:MM)."""
    day = parse_date(visit_date) if len(str(visit_date or "").strip()) == 10 else None
    start = parse_hhmm(window_start)
    if not day or not start:
        return None
    return next(
        (
            w
            for w in looked_up(conv, key)
            if w["date"] == day.isoformat() and w["start"] == start
        ),
        None,
    )


TIME_OF_DAY = ("morning", "afternoon", "any")


def part_problem(time_of_day: str, allowed=TIME_OF_DAY) -> str:
    """An error naming the allowed values when time_of_day isn't one of them, else "". Blank
    counts as 'any'."""
    part = str(time_of_day or "").strip().lower()
    if not part or part in allowed:
        return ""
    values = ", ".join(f"'{v}'" for v in allowed)
    return f"NOT A TIME OF DAY: time_of_day {time_of_day!r} must be one of {values}. Call again with one of them."


def lookup(conv, key: str, preferred_date: str, time_of_day: str = "") -> dict:
    """Resolve the day the caller asked for and look up the windows around it.

    Returns {"mode", "day", "windows", "problem", "part"}; the windows are stored for the write
    tool, which only accepts one of them. time_of_day ('morning' or 'afternoon', as the model
    passed it) only words the answer: every window is still returned."""
    mode, day, problem = resolve_day(conv, preferred_date)
    if problem or mode == "none":
        return {"mode": mode, "day": None, "windows": [], "problem": problem}
    first, _ = api_client.first_bookable(conv)
    if mode == "today" and first <= today(conv):
        mode = "day"  # the notice allows same-day visits
    if mode == "day" and day > api_client.last_bookable(conv):
        return {"mode": "none", "day": None, "windows": [], "problem": too_far(conv)}
    if mode == "day" and not api_client.is_working_day(day):
        return {"mode": "none", "day": None, "windows": [], "problem": closed_day(day)}
    if mode == "day" and day < first:
        mode = "too_soon"
    windows = api_client.windows_around(
        conv, None if mode in ("earliest", "today", "too_soon") else day
    )
    store_windows(conv, key, windows)
    return {
        "mode": mode,
        "day": day,
        "windows": windows,
        "problem": "",
        "part": time_of_day if time_of_day in ("morning", "afternoon") else "",
    }


def closed_day(day: date) -> str:
    return (
        f"CLOSED: technicians don't go out on {day.strftime('%A')}s ({date_in_words(day)}). "
        "Tell them, and ask which other day suits them; then call again with it."
    )


def too_far(conv) -> str:
    ahead = policy.say_ahead(api_client.horizon_days(conv))
    return (
        f"TOO FAR AHEAD. Say: \"I'm afraid we can only book visits up to {ahead} ahead. Is there "
        'an earlier day that would work?" Then call this again with their answer.'
    )


def no_availability(conv) -> str:
    """The handoff line when nothing is open up to the booking horizon."""
    within = policy.say_horizon(api_client.horizon_days(conv))
    return (
        f"I'm sorry, I can't see any openings in {within}. Let me put you through to our "
        "team, who may be able to fit you in. One moment, please."
    )


def regular_from(conv) -> str:
    """When regular visits start, for the urgent offer: 'from tomorrow', 'from today', 'from
    Friday the 23rd'."""
    first, cutoff = api_client.first_bookable(conv)
    if cutoff is not None and cutoff.strftime("%H:%M") > api_client.WINDOWS[-1][0]:
        first += timedelta(days=1)  # a short notice that runs past today's last window
    said = say_day(first.isoformat(), today(conv))
    return f"from {said}"


def day_part(iso: str, part: str, now: date) -> str:
    """'this afternoon', 'tomorrow morning', 'Thursday morning', 'Wednesday the 11th, in the
    afternoon'."""
    day = short_day(iso, now)
    if day == "today":
        return f"this {part}"
    if day == "tomorrow" or " the " not in day:
        return f"{day} {part}"
    return f"{day}, in the {part}"


def _on(phrase: str) -> str:
    return (
        phrase if phrase.startswith(("tomorrow", "today", "this ")) else f"on {phrase}"
    )


MAX_LISTED = 5  # windows listed at once, nearest first: two to offer, up to three more
OFFERED = 2


def _starts(window: dict) -> datetime:
    return datetime.fromisoformat(f"{window['date']}T{window['start']}")


def nearest(
    windows: list[dict], anchor: datetime, skip=(), cap: int = MAX_LISTED
) -> list[dict]:
    """The windows nearest `anchor` first, capped. Reshaping only: nothing is filtered by what
    the caller said; the model chooses from the list."""
    pool = [w for w in windows if window_key(w) not in {window_key(s) for s in skip}]
    return sorted(pool, key=lambda w: (abs(_starts(w) - anchor), _starts(w)))[:cap]


def around_full_day(windows: list[dict], day: date) -> list[dict]:
    """A fully booked day: the nearest window on the nearest day before and on the nearest day
    after (two after when there's no day before)."""
    iso = day.isoformat()
    before = [w for w in windows if w["date"] < iso][-1:]
    after = [w for w in windows if w["date"] > iso]
    after = [w for w in after if w["date"] == after[0]["date"]][:1] if after else []
    pair = before + after
    if len(pair) < 2:
        pair += nearest(
            windows,
            datetime.combine(day, datetime.min.time()),
            skip=pair,
            cap=2 - len(pair),
        )
    return sorted(pair, key=_starts)


def named_part(iso: str, part: str, now: date) -> str:
    """day_part, with tomorrow's weekday: 'tomorrow, Thursday afternoon'."""
    if date.fromisoformat(iso) == now + timedelta(days=1):
        return f"tomorrow, {date.fromisoformat(iso).strftime('%A')} {part}"
    return day_part(iso, part, now)


def window_line(window: dict, now: date) -> str:
    """'- tomorrow, Thursday afternoon, between 1 and 4 (2026-10-22 13:00)'."""
    said = named_part(window["date"], part_of_day(window), now)
    return f"- {said}, {between(window)} ({window['date']} {window['start']})"


def listing(windows: list[dict], now: date) -> str:
    return "\n".join(window_line(w, now) for w in windows)


def _call_now(write_tool: str, window: dict, what: str) -> str:
    return (
        f"Before you say anything, call {write_tool} now with {window['date']} {window['start']} "
        f"and caller_confirmed='false'. It returns what to say: {what}, and the question. Say "
        "only that."
    )


def _if_asked(windows: list[dict], window: dict, now: date) -> str:
    others = nearest(windows, _starts(window), skip=[window], cap=MAX_LISTED - OFFERED)
    return (
        f"\nOnly if they ask for another time:\n{listing(others, now)}"
        if others
        else ""
    )


def offer(windows: list[dict], anchor: datetime, now: date, skip=()) -> str:
    """The two windows nearest the request to offer, then up to three more held back."""
    near = nearest(windows, anchor, skip=skip)
    text = f"Offer:\n{listing(near[:OFFERED], now)}"
    if near[OFFERED:]:
        text += (
            "\nOnly if those two don't fit what they said or they ask for others (a time no "
            "window reaches, such as after work: say when the latest window ends, then offer "
            "these instead of a transfer):\n"
        ) + listing(near[OFFERED:], now)
    return text


PICK = 'Then "Would either of those work?"'


def day_check(found: dict) -> str:
    """The day looked up, read back with its weekday, for the model to check against what the
    caller said. Blank for the earliest."""
    day = found.get("day")
    if not day or found.get("mode") == "earliest":
        return ""
    return (
        f"\nDay looked up: {date_in_words(day)}. If that isn't the day "
        "they said (another weekday, say), check with them which they meant before offering."
    )


def availability_text(conv, found: dict, write_tool: str, task: str = "book") -> str:
    """The lookup shaped for the model, like the kitchen template: whether the time asked for
    is free (then that alone); otherwise the nearest open windows first, capped, and one line
    on what to do. `task` "move" is worded through the write tool's own question. Ends with
    the day looked up in words."""
    return _availability_text(conv, found, write_tool, task) + day_check(found)


def _availability_text(conv, found: dict, write_tool: str, task: str) -> str:
    now = words_now(conv)
    windows = found["windows"]
    first = windows[0]
    if found["mode"] == "earliest":
        return (
            f"EARLIEST: the earliest is {say_window(first, now)}. "
            f"{_call_now(write_tool, first, 'the earliest window')}"
            + _if_asked(windows, first, now)
        )
    if found["mode"] in ("today", "too_soon"):
        notice = policy.notice_phrase(policy.min_booking_notice_minutes(conv))
        refusal = (
            "We can't book regular visits for the same day, I'm afraid."
            if found["mode"] == "today"
            else f"We need {notice} for a regular visit, I'm afraid."
        )
        return (
            f"NOT FREE: too soon for a regular visit. Say: \"{refusal} The earliest I've got is "
            f"{day_part(first['date'], part_of_day(first), now)}, "
            f'{between(first)}. Would that work for you?" On a yes, call {write_tool} with it '
            "and caller_confirmed='false'." + _if_asked(windows, first, now)
        )
    day = found["day"]
    iso = day.isoformat()
    that_day = {part_of_day(w): w for w in windows if w["date"] == iso}
    asked = found.get("part", "")
    if not that_day:
        said = short_day(iso, now)
        return (
            f"NOT FREE: {said} is fully booked.\n{listing(around_full_day(windows, day), now)}\n"
            f"Say \"I'm sorry, we're fully booked {_on(said)}. The closest I've got is …\" with "
            f'these, then "Would either of those work?"'
        )
    if asked and asked not in that_day:
        booked = named_part(iso, asked, now)
        anchor = datetime.fromisoformat(
            f"{iso}T{'09:00' if asked == 'morning' else '13:00'}"
        )
        return (
            f"NOT FREE: {booked} is fully booked.\n{offer(windows, anchor, now)}\n"
            f"Say \"We're fully booked {_on(booked)}, I'm afraid, but I could do …\". {PICK}"
        )
    if asked or len(that_day) == 1:
        free = that_day[asked] if asked else next(iter(that_day.values()))
        return (
            f"FREE: the window they asked for is open: {say_window(free, now)}. Offer nothing "
            f"else. {_call_now(write_tool, free, 'that the window is free')}"
            + _if_asked(windows, free, now)
        )
    am, pm = that_day["morning"], that_day["afternoon"]
    return (
        f"FREE: both windows on {say_day(iso, now)}.\n{listing([am, pm], now)}\n"
        f"Ask: \"We've got {day_part(iso, 'morning', now)}, {between(am)}, or the afternoon, "
        f'{between(pm)}. Which would suit you better?"'
    )


def taken_text(conv, found: dict, window: dict, opening: str) -> str:
    """The write-time refusal when the chosen window has just gone: the nearest others."""
    others = offer(found["windows"], _starts(window), words_now(conv), skip=[window])
    return (
        f"{opening}: that window was taken just now.\n{others}\n"
        f"Say \"I'm sorry, that window's just been taken. I could do …\". {PICK}"
    )


# --- Upcoming visits --------------------------------------------------------


def describe_visit(appt: dict, conv) -> str:
    """'a technician coming tomorrow, between 9 and noon, for the leak under your sink'."""
    text = f"a technician coming {say_window(appt, today(conv))}"
    if appt.get("issue"):
        text += f", for {appt['issue']}"
    return text


def visit_label(appt: dict, conv) -> str:
    """'tomorrow morning', 'Friday afternoon': how two visits are named side by side."""
    day = short_day(appt["date"], today(conv))
    return (
        f"this {part_of_day(appt)}" if day == "today" else f"{day} {part_of_day(appt)}"
    )


def upcoming_visits(conv) -> list[dict]:
    customer = idnv.customer(conv)
    if not customer:
        return []
    return api_client.list_appointments(conv, customer["id"])


def selected_visit(conv) -> dict | None:
    wanted = conv.state.selected_appointment_id
    return next((a for a in upcoming_visits(conv) if a["id"] == wanted), None)


def select_visit_for_task(conv, task: str) -> str:
    """Pick the visit a check / move / cancel is about and say what to do.

    One visit: it is selected. Two: name both and ask which. Three or more: ask about the
    soonest and say how many others there are. None: the caller is offered a new booking."""
    visits_ = upcoming_visits(conv)
    kept = next(
        (v for v in visits_ if v["id"] == conv.state.selected_appointment_id), None
    )
    if kept:
        # Switched task about the visit they've just heard (cancel -> move): don't ask again.
        return f"VISIT: {describe_visit(kept, conv)}."
    conv.state.selected_appointment_id = ""
    if not visits_:
        conv.write_metric("NO_UPCOMING_VISIT", task)
        return (
            "There are no upcoming visits on this account. Say: \"I can't see any upcoming visits "
            'on your account. Would you like me to book one?" If they do, call '
            "handle_service_request."
        )
    if len(visits_) == 1:
        conv.state.selected_appointment_id = visits_[0]["id"]
        return f"VISIT: {describe_visit(visits_[0], conv)}."
    if len(visits_) == 2:
        a, b = (visit_label(v, conv) for v in visits_)
        jobs = "; ".join(
            f"{visit_label(v, conv)} is on {v['date']}"
            + (f", for {v['issue']}" if v.get("issue") else "")
            for v in visits_
        )
        return (
            f"The caller has two upcoming visits ({jobs}). If they've already said which (a day, "
            "a part of the day, or what the visit is for), call choose_visit with its date now, "
            f'without asking. Otherwise say: "I can see two visits: {a} and {b}. Which one is it '
            'about?" Then call choose_visit with its date.'
        )
    soonest = visits_[0]
    others = len(visits_) - 1
    return (
        f"The caller has {len(visits_)} upcoming visits. Unless they've already said which, ask "
        f'about the soonest and say how many others there are, like: "Is it about '
        f"{describe_visit(soonest, conv).replace('a technician coming', 'the visit')}? You've "
        f'got {others} others booked as well." Then call choose_visit with the date they mean.'
    )


def choose_visit_by_date(conv, visit_date: str, time_of_day: str) -> dict | None:
    part = (time_of_day or "").strip().lower()
    wanted = parse_date(visit_date)
    matches = [
        a
        for a in upcoming_visits(conv)
        if (not wanted or a["date"] == wanted.isoformat())
        and (part not in ("morning", "afternoon") or part_of_day(a) == part)
    ]
    if len(matches) == 1:
        conv.state.selected_appointment_id = matches[0]["id"]
        return matches[0]
    return None


# --- The someone-home sentence -----------------------------------------------


def home_line(conv) -> str:
    """For an indoor visit: who must be home, from policy_adult_present_required ('Someone 18
    or over will need to be home to let the technician in.'), or '' when nobody has to be."""
    return policy.home_sentence(conv)


# --- Readbacks --------------------------------------------------------------


def readback_text(conv, key: str, fields: list[tuple[str, str]]) -> tuple[dict, str]:
    """What to read back for `key`: every field the first time, then only the fields whose
    value changed since the last readback.

    Returns (fields to say, mode): mode is "full" the first time, "changes" when some fields
    changed, and "none" when the caller has already heard all of it. A full or changed readback
    marks the question as asked this turn."""
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    last = store.get(key)
    current = {label: value for label, value in fields if value}
    conv.state.readbacks = {**store, key: current}
    changed = {
        label: value
        for label, value in current.items()
        if last is None or last.get(label) != value
    }
    if last is None or changed:
        mark_question(conv, key)  # the caller is about to hear it and be asked
    if last is None:
        return current, "full"
    return changed, ("changes" if changed else "none")


def readback_is_current(conv, key: str, fields: list[tuple[str, str]]) -> bool:
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    current = {label: value for label, value in fields if value}
    return store.get(key) == current


def heard(conv, key: str) -> dict:
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    return dict(store.get(key) or {})


def forget_readback(conv, key: str) -> None:
    store = dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}
    store.pop(key, None)
    conv.state.readbacks = store


# --- Questions ----------------------------------------------------------------

NOT_DONE_YET = "NOT DONE YET"


def mark_question(conv, key: str, line: str = "") -> None:
    """Record the line the question for `key` was given with, so a no or a hedge can give
    it again."""
    if line:
        lines = (
            dict(conv.state.question_lines)
            if isinstance(conv.state.question_lines, dict)
            else {}
        )
        lines[key] = line
        conv.state.question_lines = lines


def question_line(conv, key: str, fallback: str = "") -> str:
    """The line the question for `key` was last given with."""
    lines = (
        conv.state.question_lines if isinstance(conv.state.question_lines, dict) else {}
    )
    return lines.get(key) or fallback


def ask_again(conv, key: str, question: str) -> str:
    """No yes to the question: nothing is written. The question comes back as data, to ask
    again after answering whatever they asked. Records it as given this turn."""
    mark_question(conv, key, question)
    conv.log.info(NOT_DONE_YET, readback=key)
    return (
        f"{NOT_DONE_YET}: nothing is done without a yes. Answer anything they asked, then say: "
        f'"{question}" Then wait for their answer.'
    )


def say_then_wait(status: str, line: str) -> str:
    """A line the caller must hear, as data: the status, the line, and to wait."""
    return f'{status}. Say: "{line}" Then wait for their answer.'


# --- Call state -------------------------------------------------------------


def identity_line(conv) -> str:
    """idnv's state line, without the dangling "caller is" when a demo caller gave no first name."""
    return re.sub(r", caller is\s*$", "", idnv.state_line(conv))


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {identity_line(conv)}",
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
