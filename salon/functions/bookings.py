"""Booking rules, readbacks and the call-state block, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- the service menu as the booking system knows it: what each service is called, how long it
  takes and which stylists do it;
- which slot to offer: the opening hours (a service must end by closing), the stylist's days,
  what's already booked, at least 2 hours' notice, a 60-day window, a first color at least
  three days out (the patch test), one offer at a time, nothing already turned down;
- the caller's day and time, as the model passes them (a YYYY-MM-DD date checked with
  functions/dates.py, a time of day, HH:MM or 'after HH:MM'), never parsed from words;
- a move or cancel inside policy_cancellation_notice brings in the cancellation policy;
- which upcoming booking the caller means;
- what the caller confirms before a write: one short question naming the action
  and the item (ask_yes_no), and which details the caller has heard, so a later change is
  confirmed again (readback_changes);
- the CALL STATE block every tool response ends with.
"""

import re
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, hours, idnv

# TEMPLATE: the service menu as the booking system knows it. Prices come from the salon's
# website; how long each takes is the booking system's (api_client.SERVICE_MINUTES).
SERVICES = {
    "womens_cut": {"label": "women's cut and style", "a": "a", "who": ["nadia", "theo", "imani"]},
    "mens_cut": {"label": "men's cut", "a": "a", "who": ["theo", "imani"]},
    "child_cut": {"label": "child's cut", "a": "a", "who": ["theo", "imani"]},
    "blowout": {"label": "blowout", "a": "a", "who": ["theo", "imani"]},
    "single_color": {"label": "all-over color", "a": "an", "who": ["nadia", "imani"], "color": True},
    "highlights": {"label": "highlights", "a": "", "who": ["nadia"], "color": True},
    "balayage": {"label": "balayage", "a": "a", "who": ["nadia"], "color": True},
    "brows": {"label": "brow shape and tint", "a": "a", "who": ["rosa"]},
    "color_consultation": {"label": "color consultation", "a": "a", "who": ["nadia", "imani"]},
}  # fmt: skip
# What find_appointment_time takes as `service`: a service id, 'cut' for a haircut that
# doesn't say whose, or 'not_offered' for something the salon doesn't do.
SERVICE_CHOICES = (*SERVICES, "cut", "not_offered")
HISTORIES = ("new", "returning")
PARTS_OF_DAY = ("morning", "afternoon", "evening")

SLOT_STEP_MINUTES = 30  # appointments start on the hour or half hour
MIN_NOTICE_MINUTES = 120  # a booking starts at least this far ahead
BOOKING_WINDOW_DAYS = 60  # nothing is offered further ahead than this
PATCH_TEST_DAYS = 3  # a first color is booked at least this many days out
PATCH_TEST_HOURS = 48  # the walk-in patch test is due this long before the color
MAX_REJECTED_OFFERS = (
    4  # offered times turned down before the caller is offered a message
)


@func_description("[UTIL] Booking rules and readback helpers, not callable directly")
def bookings(conv: Conversation):
    return "Booking helpers module."


def attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


# --- Today ------------------------------------------------------------------


def today(conv) -> date:
    """The salon's local date (start_function stores it as today_iso)."""
    return dates.today(conv)


def now(conv) -> datetime:
    return dates.now(conv)


# --- Parsing what the model passes ------------------------------------------


def blank(text) -> bool:
    return str(text or "").strip().lower() in (
        "",
        "na",
        "n/a",
        "none",
        "-",
        "null",
        "unknown",
    )


def exact(value, allowed) -> str:
    """The value when it is exactly one of `allowed` (any case); "" otherwise."""
    text = str(value or "").strip().lower()
    return text if text in allowed else ""


def parse_service(value) -> str:
    """One of SERVICE_CHOICES, exactly as passed; '' for blank or anything else."""
    return exact(value, SERVICE_CHOICES)


def is_color(service: str) -> bool:
    return bool(SERVICES.get(service, {}).get("color"))


def parse_history(value) -> str:
    """'new' or 'returning', exactly as passed; '' for anything else."""
    return exact(value, HISTORIES)


def parse_stylist(value) -> str:
    """A stylist id or 'any', exactly as passed; '' for blank, 'unknown' for anything else."""
    if blank(value):
        return ""
    return exact(value, (*api_client.STYLISTS, "any")) or "unknown"


def when_wanted(conv, day_value, time_value):
    """The model's day and time, checked: (day, wanted, error). day is 'YYYY-MM-DD', '' for
    any day ('any'), or None when not passed; wanted is ['part', morning|afternoon|evening],
    ['exact', 'HH:MM'], ['after', 'HH:MM'], [] for any time ('any'), or None when not passed.
    The error says what to pass or ask instead."""
    day = None
    if exact(day_value, ("any",)):
        day = ""
    elif not blank(day_value):
        found, error = dates.check_day(conv, day_value)
        if error or found is None:
            return None, None, f"{error} For no particular day, pass 'any'."
        day = found.isoformat()
    wanted = None
    text = str(time_value or "").strip().lower()
    if text == "any":
        wanted = []
    elif text in PARTS_OF_DAY:
        wanted = ["part", text]
    elif not blank(text):
        after = text.startswith("after ")
        at = dates.hhmm(text.removeprefix("after ").strip())
        if at is None:
            return (
                None,
                None,
                (
                    "The time must be 'morning', 'afternoon', 'evening', 'any', a start time as "
                    "HH:MM (24-hour: 2:30pm is 14:30), or 'after HH:MM' for that time or later. If "
                    "the caller didn't say am or pm and it isn't clear, ask them, then call again."
                ),
            )
        wanted = ["after" if after else "exact", at.strftime("%H:%M")]
    return day, wanted, ""


def say_wanted(conv, day: str, wanted) -> str:
    """'Friday the 16th, after 2pm' for the CALL STATE; '' for no preference."""
    parts = [short_date(conv, day)] if day else []
    if wanted:
        kind, value = wanted
        if kind == "part":
            parts.append(value)
        else:
            parts.append(
                f"{'after ' if kind == 'after' else 'at '}{hours.say_time(value)}"
            )
    return ", ".join(parts)


def minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _time_ok(start: str, wanted) -> bool:
    kind, value = wanted
    minute = minutes(start)
    if kind == "part":
        return {
            "morning": minute < 12 * 60,
            "afternoon": 12 * 60 <= minute < 17 * 60,
            "evening": minute >= 17 * 60,
        }[value]
    if kind == "after":
        return minute >= minutes(value)
    if kind == "exact":
        return start == value
    return True


# --- Saying things ----------------------------------------------------------


def say_date(conv, day_iso: str) -> str:
    day = date.fromisoformat(day_iso)
    text = f"{day.strftime('%A')}, {day.strftime('%B')} {dates.ordinal(day.day)}"
    if day == today(conv):
        return f"today, {text}"
    if day == today(conv) + timedelta(days=1):
        return f"tomorrow, {text}"
    return text


def short_date(conv, day_iso: str) -> str:
    """As briefly as a question needs: 'today', 'tomorrow', 'Friday the 23rd'
    within two weeks, else 'Friday, November 13th'."""
    day = date.fromisoformat(day_iso)
    ahead = (day - today(conv)).days
    if ahead == 0:
        return "today"
    if ahead == 1:
        return "tomorrow"
    if 0 < ahead < 14:
        return f"{day.strftime('%A')} the {dates.ordinal(day.day)}"
    return f"{day.strftime('%A')}, {day.strftime('%B')} {dates.ordinal(day.day)}"


def say_when(conv, day_iso: str, start: str) -> str:
    return f"{say_date(conv, day_iso)} at {hours.say_time(start)}"


def short_when(conv, day_iso: str, start: str) -> str:
    """'tomorrow at 10am', 'on Friday the 23rd at 2pm'."""
    when = f"{short_date(conv, day_iso)} at {hours.say_time(start)}"
    return when if when.startswith(("today", "tomorrow")) else f"on {when}"


def label(service: str) -> str:
    return SERVICES.get(service, {}).get("label", "appointment")


def a_label(service: str) -> str:
    """'a men's cut', 'an all-over color', 'highlights'."""
    article = SERVICES.get(service, {}).get("a", "an")
    return f"{article} {label(service)}".strip()


def stylist_name(stylist: str) -> str:
    return stylist.capitalize() if stylist else ""


def describe(conv, booking: dict) -> str:
    """ "a men's cut with Theo on Friday, October 16th at 3pm"."""
    when = say_when(conv, booking["date"], booking["time"])
    if not when.startswith(("today", "tomorrow")):
        when = f"on {when}"
    return (
        f"{a_label(booking['service'])} with {stylist_name(booking['stylist'])} {when}"
    )


def who_does(service: str) -> str:
    names = [stylist_name(s) for s in SERVICES[service]["who"]]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


# --- Choosing a slot --------------------------------------------------------


def earliest_day(conv, service: str, first_color: bool) -> date:
    if first_color and is_color(service):
        return today(conv) + timedelta(days=PATCH_TEST_DAYS)
    return today(conv)


def _free(
    conv, service: str, stylist: str, day: date, start: str, ignore_id: str
) -> bool:
    length = api_client.SERVICE_MINUTES[service]
    begin = minutes(start)
    for busy_start, busy_end in api_client.busy_ranges(conv, stylist, day, ignore_id):
        if begin < busy_end and busy_start < begin + length:
            return False
    return True


def open_starts(
    conv, service: str, stylist: str, day: date, first_color: bool, ignore_id: str = ""
) -> list[str]:
    """Start times free on `day` with this stylist for this service, earliest first."""
    if stylist not in SERVICES[service]["who"] or not api_client.works_on(stylist, day):
        return []
    if day < earliest_day(conv, service, first_color) or day > today(conv) + timedelta(
        days=BOOKING_WINDOW_DAYS
    ):
        return []
    length = api_client.SERVICE_MINUTES[service]
    soonest = None
    if day == today(conv):
        moment = now(conv) + timedelta(minutes=MIN_NOTICE_MINUTES)
        soonest = moment.hour * 60 + moment.minute
    starts = []
    for opens, closes in hours.slot_shifts(conv, day):
        first = -(-opens // SLOT_STEP_MINUTES) * SLOT_STEP_MINUTES
        for minute in range(first, closes - length + 1, SLOT_STEP_MINUTES):
            start = hhmm(minute)
            if (soonest is None or minute >= soonest) and _free(
                conv, service, stylist, day, start, ignore_id
            ):
                starts.append(start)
    return starts


def _slots(
    conv, service, stylists, start: date, end: date, first_color, declined, ignore_id
):
    day = start
    while day <= end:
        found = []
        for stylist in stylists:
            for t in open_starts(conv, service, stylist, day, first_color, ignore_id):
                if f"{day.isoformat()} {t} {stylist}" not in declined:
                    found.append((day, t, stylist))
        # Earliest time first; stylists in the salon's order on a tie.
        yield from sorted(found, key=lambda s: (s[1], stylists.index(s[2])))
        day += timedelta(days=1)


def _pick(found: list, wanted: tuple[str, str]):
    """The first slot that fits the time wanted; for an exact time with none free, the
    nearest time on the first day that has any."""
    exact = [s for s in found if _time_ok(s[1], wanted)]
    if exact:
        return exact[0]
    if wanted[0] == "exact" and found:
        first_day = [s for s in found if s[0] == found[0][0]]
        target = minutes(wanted[1])
        return min(first_day, key=lambda s: abs(minutes(s[1]) - target))
    return None


def find_slot(
    conv,
    service: str,
    stylist: str,
    day: str,
    wanted,
    first_color: bool = False,
    declined=(),
    ignore_id: str = "",
) -> tuple[dict | None, str]:
    """The one slot to offer, and anything to tell the caller about it.

    `day` is a YYYY-MM-DD the model passed ('' for any day) and `wanted` the time from
    when_wanted. Returns ({'date', 'time', 'stylist'}, note), or (None, note) when nothing
    can be offered; the note then says why and what to do. The note is empty when the slot
    matches what the caller asked for.
    """
    declined = set(declined)
    stylists = list(SERVICES[service]["who"]) if stylist in ("", "any") else [stylist]
    wanted = tuple(wanted or ("", ""))
    first = earliest_day(conv, service, first_color)
    last = today(conv) + timedelta(days=BOOKING_WINDOW_DAYS)
    asked = (date.fromisoformat(day), date.fromisoformat(day)) if day else None
    who = "" if stylist in ("", "any") else f" with {stylist_name(stylist)}"
    nothing = (
        f"Nothing is available for {a_label(service)}{who} in the next {BOOKING_WINDOW_DAYS} "
        "days. Say so and offer to take a message for the manager (call start_message)."
    )

    if asked and asked[1] < today(conv):
        return None, "That date has already passed. Ask which day they meant."
    if asked and asked[0] > last:
        return None, (
            f"Bookings open only {BOOKING_WINDOW_DAYS} days ahead. Say so and ask for a sooner day."
        )
    args = (first_color, declined, ignore_id)
    start = max(asked[0], first) if asked else first
    end = min(asked[1], last) if asked else last
    in_range = (
        list(_slots(conv, service, stylists, start, end, *args)) if start <= end else []
    )
    picked = _pick(in_range, wanted)
    if picked:
        note = ""
        if wanted[0] == "exact" and picked[1] != wanted[1]:
            note = (
                f"{hours.say_time(wanted[1])} isn't available; {hours.say_time(picked[1])} is the "
                "nearest. Say so briefly."
            )
        return {
            "date": picked[0].isoformat(),
            "time": picked[1],
            "stylist": picked[2],
        }, note

    later = list(_slots(conv, service, stylists, start, last, *args))
    picked = _pick(later, wanted) or (later[0] if later else None)
    if not picked:
        anything = list(_slots(conv, service, stylists, first, last, *args))
        if not anything:
            return None, nothing
        picked = anything[0]
    slot = {"date": picked[0].isoformat(), "time": picked[1], "stylist": picked[2]}

    part = ""
    if wanted[0] == "part":
        part = f" in the {wanted[1]}"
    elif wanted[0] in ("after", "exact"):
        part = f" {wanted[0].replace('exact', 'at')} {hours.say_time(wanted[1])}"
    if asked and asked[0] == asked[1]:
        day = asked[0]
        if hours.shifts_on(conv, day) == []:
            why = f"We're closed on {day.strftime('%A')}s"
        elif day < first and first_color and is_color(service):
            why = (
                f"A first color needs a patch test at least {PATCH_TEST_HOURS} hours before, so "
                f"it can't be {short_date(conv, day.isoformat())}"
            )
        elif len(stylists) == 1 and not api_client.works_on(stylists[0], day):
            why = f"{stylist_name(stylists[0])} doesn't work on {day.strftime('%A')}s"
        elif day == today(conv) and not in_range:
            why = f"Nothing is available today{part}; bookings need at least 2 hours' notice"
        else:
            why = f"Nothing is available {short_date(conv, day.isoformat())}{part}{who}"
    elif asked:
        why = f"Nothing is available then{part}{who}"
    elif declined:
        why = "That was the last time that matched"
    else:
        why = f"Nothing is available{part}{who} soon"
    nearest = short_when(conv, slot["date"], slot["time"]).removeprefix("on ")
    return (
        slot,
        f"{why}; {nearest} with {stylist_name(slot['stylist'])} is the nearest. Say so briefly.",
    )


def notice_hours(conv) -> int:
    """policy_cancellation_notice in hours ("24 hours", "2 days", "48"); 0 when blank or
    unreadable (no notice rule)."""
    text = attr(conv, "policy_cancellation_notice").lower()
    match = re.search(r"(\d+)\s*(day|hour|hr|h\b)?", text)
    if not match:
        return 0
    return int(match.group(1)) * (24 if (match.group(2) or "").startswith("day") else 1)


def cancellation_policy(conv) -> str:
    """The policy as a sentence, from policy_cancellation_notice and policy_cancellation_fee;
    empty when there's no notice rule."""
    notice = attr(conv, "policy_cancellation_notice")
    if not notice_hours(conv):
        return ""
    fee = attr(conv, "policy_cancellation_fee")
    owner = f"{notice}'" if notice.endswith("s") else notice
    line = f"We ask for {owner} notice to change or cancel"
    if fee:
        return f"{line}, and a late change or a missed appointment may cost {fee}."
    return f"{line}."


def is_late_notice(conv, booking: dict) -> bool:
    hours_needed = notice_hours(conv)
    if not hours_needed:
        return False
    start = datetime.fromisoformat(f"{booking['date']}T{booking['time']}")
    return start - now(conv) < timedelta(hours=hours_needed)


def late_notice_line(conv, booking: dict) -> str:
    """The cancellation policy, when the booking is inside the notice period."""
    if not is_late_notice(conv, booking):
        return ""
    return (
        "This is inside the notice period. Before the question, tell the caller: "
        f'"{cancellation_policy(conv)}"'
    )


def patch_test_rule() -> str:
    """The patch-test rule the booking code enforces, for the topics."""
    return (
        f"A first color needs a patch test at least {PATCH_TEST_HOURS} hours before, so "
        f"it's booked no earlier than {PATCH_TEST_DAYS} days from today."
    )


# --- Readbacks --------------------------------------------------------------


def readback_changes(conv, key: str, fields: list[tuple[str, str]]) -> tuple[dict, str]:
    """{label: value} for what the caller hasn't heard yet, and the mode: "full" the
    first time, "changes" when some fields changed, "none" when nothing did."""
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    last = store.get(key)
    current = {name: value for name, value in fields if value}
    conv.state.readbacks = {**store, key: current}
    if last is None:
        return current, "full"
    changed = {
        name: value for name, value in current.items() if last.get(name) != value
    }
    return changed, ("changes" if changed else "none")


def readback_is_current(conv, key: str, fields: list[tuple[str, str]]) -> bool:
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    return store.get(key) == {name: value for name, value in fields if value}


def forget_readback(conv, key: str) -> None:
    store = dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}
    store.pop(key, None)
    conv.state.readbacks = store


# --- Confirmations ---------------------------------------------------------------


def ask_again(question: str, on_yes: str) -> str:
    """The caller hedged ("hmm", "I think so?") or asked something back, not a yes or an
    acknowledgement: write nothing and ask the same question again, word for word."""
    return (
        f'NOT DONE YET: no yes yet. Ask "{question}?" if you haven\'t yet this turn, then wait '
        f"for their answer. {on_yes}"
    )


def ask_yes_no(question: str, also_changed: str = "", lead: str = "") -> str:
    """A write tool's confirmation: one short question naming the action and
    the item. The question is the readback; only a changed detail the question doesn't
    name (also_changed) or a required notice (lead) comes before it."""
    before = " ".join(
        x
        for x in (
            lead,
            f"Say only what else changed ({also_changed})." if also_changed else "",
        )
        if x
    )
    if before:
        return (
            f"{before} Then ask: '{question}?' End your reply with that question and "
            "wait for the answer."
        )
    return (
        f"Ask just this, with no readback before it: '{question}?' End your reply "
        "with that question and wait for the answer."
    )


def is_true(value) -> bool:
    return str(value or "").strip().lower() == "true"


# --- Existing bookings ------------------------------------------------------


def upcoming(conv) -> list[dict]:
    client = idnv.customer(conv)
    if not client:
        return []
    return api_client.list_bookings(conv, client["id"])


def selected(conv) -> dict | None:
    wanted = conv.state.selected_booking_id
    return next((b for b in upcoming(conv) if b["id"] == wanted), None)


def select_for_task(conv, task: str) -> str:
    """Pick the booking a move or cancel is about. One: selected. Several: the soonest
    is selected and the others are named. None: no dead end."""
    conv.state.selected_booking_id = ""
    listed = upcoming(conv)
    if not listed:
        conv.write_metric("NO_UPCOMING_BOOKING", task)
        conv.exit_flow()
        return (
            "There's no upcoming booking under this name and number. Tell the caller that, and "
            "ask if they'd like to book one (if yes, call start_booking). If they're sure they "
            "have one, offer to take a message for the manager (call start_message)."
        )
    conv.state.selected_booking_id = listed[0]["id"]
    if len(listed) == 1:
        return ""
    others = "; ".join(describe(conv, b) for b in listed[1:])
    return (
        f"The caller has {len(listed)} upcoming bookings. The question below is about the "
        f"soonest; mention they also have {others}. If they mean another one, call "
        "choose_booking with its date."
    )


def found_from(conv) -> str:
    """How the caller was found, said once so they know why they weren't asked."""
    if idnv.state(conv).get("method") == "caller_id":
        return "Say you've found their booking from the number they're calling from. "
    return ""


def choose(conv, booking_date: str) -> dict | None:
    day = dates.iso(booking_date)
    matches = [b for b in upcoming(conv) if day and b["date"] == day.isoformat()]
    if len(matches) == 1:
        conv.state.selected_booking_id = matches[0]["id"]
        return matches[0]
    return None


# --- Call state -------------------------------------------------------------


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {idnv.state_line(conv)}",
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
