"""Tours of the center: free times, the readback and the call-state block.

Tours start at center.TOUR_TIMES on center.TOUR_WEEKDAYS, from tomorrow to three weeks ahead,
on days the center is open and within its hours. With blank hours the tour calendar uses
hours.DEFAULT_TOUR_HOURS, never spoken. The caller hears one free time, and a second only if
the first doesn't suit; a tour is booked on a yes to one question naming the day and time.

With Cal.com attached (pre-release and live): when the center has several event types the
caller chooses one before times are offered, only tour times Cal.com has free are offered, and
the caller's email is asked for last and read back in the booking question.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    center,
    confirm,
    connectors_calendar,
    contact,
    dates,
    hours,
)

READBACK_KEY = "tour"
ON_YES = "On a yes or an acknowledgement ('okay', 'sure'), call book_tour with caller_confirmed='true'."
MAX_UNCLEAR_EMAIL = 3
MAX_UNCLEAR_TYPE = 3
NO_EMAIL = "none"
# The format check only: the model spells the address (book_tour's email parameter).
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)


@func_description("[UTIL] Tour helpers, not callable directly")
def tours(conv: Conversation):
    return "Tour helpers module."


def fresh() -> dict:
    return {
        "offered": [],
        "slot": "",
        "ref": "",
        **contact.fresh(),
        "email": "",
        "email_unclear": 0,
        "no_email": False,
        "email_needed": False,
        # Cal.com event types to choose from (several visible, no calcom_event_type_id) and the
        # one chosen, as {"id", "title", "minutes"}.
        "types": [],
        "type": None,
        "type_unclear": 0,
    }


def request(conv) -> dict:
    """The tour request. `email_needed`: Cal.com books this call, so the caller's email is asked
    for (its confirmation goes there); never on test calls or without Cal.com."""
    tour = conv.state.tour
    tour = {**fresh(), **tour} if isinstance(tour, dict) else fresh()
    tour["email_needed"] = api_client.calendar_attached(conv)
    return tour


def save(conv, tour: dict) -> None:
    conv.state.tour = tour


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def free_slots(
    conv, first: date, last: date, event_type: int | None = None
) -> list[str]:
    """Every free tour start between the two days, as 'YYYY-MM-DDTHH:MM': with Cal.com attached,
    the tour times it has a free slot starting at (it raises CalendarError when it can't say);
    otherwise the mock tour calendar's."""
    calendar = api_client.free_starts(conv, first, last, event_type)
    slots = []
    d = first
    while d <= last:
        if d.weekday() in center.TOUR_WEEKDAYS:
            shifts = hours.tour_shifts_on(conv, d)
            for hhmm in center.TOUR_TIMES:
                start = _minutes(hhmm)
                fits = any(
                    o <= start and start + center.TOUR_MINUTES <= c for o, c in shifts
                )
                slot = f"{d.isoformat()}T{hhmm}"
                free = slot in calendar if calendar is not None else None
                if free is None:
                    free = api_client.tour_slot_free(conv, slot)
                if fits and free:
                    slots.append(slot)
        d += timedelta(days=1)
    if calendar and not slots:
        # Cal.com has free starts, but none at a tour time (e.g. its slots start on the hour):
        # the caller hears that nothing is free, so leave a trace for whoever set it up.
        conv.log.warning(
            "Cal.com has free starts but none at a tour time", starts=len(calendar)
        )
    return slots


def window(conv) -> tuple[date, date]:
    t = dates.today(conv)
    return t + timedelta(days=1), t + timedelta(days=center.TOUR_MAX_DAYS_AHEAD)


def say_slot(conv, slot: str) -> str:
    """'tomorrow at 9:30am' or 'Thursday, November 5th at 3:30pm': always with the month, so a
    weekday and a day number alone can't be taken for another month."""
    day = dates.iso(slot[:10])
    ahead = (day - dates.today(conv)).days
    said = (
        ["today", "tomorrow"][ahead] if ahead in (0, 1) else dates.say_date(conv, day)
    )
    return f"{said} at {hours.say_time(slot[11:16])}"


def in_part(slot: str, time_of_day: str) -> bool:
    """Whether the slot falls in the part of the day; any slot does when none was said."""
    tod = dates.time_of_day(time_of_day)
    if tod == "morning":
        return slot[11:16] < "12:00"
    if tod in ("afternoon", "evening"):
        return slot[11:16] >= "12:00"
    return True


def pick(conv, tour: dict, day: date | None, time_of_day: str) -> list[str]:
    """Two times: on the day asked for (matching morning or afternoon when said) first, then
    the nearest after it that matches. Raises CalendarError when Cal.com can't say what is
    free."""
    first, last = window(conv)
    slots = free_slots(conv, first, last, type_id(tour))

    def matches(slot: str) -> bool:
        return in_part(slot, time_of_day)

    start = day.isoformat() if day else first.isoformat()
    ordered = [s for s in slots if s >= start] + [s for s in slots if s < start]
    picked = [s for s in ordered if s.startswith(start) and matches(s)]
    picked += [s for s in ordered if s not in picked and matches(s)]
    picked += [s for s in ordered if s not in picked]
    return picked[:2]


def match_slot(tour: dict, value) -> str:
    """The offered slot the caller picked, by the id find_tour_slots gave; '' when it isn't
    one of the offers."""
    text = str(value or "").strip()
    return text if text in tour["offered"] else ""


# --- Cal.com: the caller's email and the kind of tour --------------------------------------


def take_email(tour: dict, email) -> str:
    """Store the email the model passed, written as an address. 'none' when the caller has or
    gives none. Returns a retry line ('attempt N of M') when it isn't an address, "" otherwise;
    an empty value changes nothing. The model does the spelling; this only checks the format."""
    text = re.sub(r"\s+", "", str(email or "")).strip(".,").lower()
    if text == NO_EMAIL:
        tour["no_email"] = True
        return ""
    if dates.blank(text):
        return ""
    if _EMAIL.match(text):
        tour["email"], tour["no_email"] = text, False
        return ""
    tour["email_unclear"] += 1
    return (
        f"NOT A FULL EMAIL ADDRESS (attempt {tour['email_unclear']} of {MAX_UNCLEAR_EMAIL}): ask "
        "them to spell it, the part before the @ first. Then call book_tour again with it "
        "written as an address, even if it's the same."
    )


def email_not_captured(tour: dict) -> bool:
    """Cal.com needs an email and this call won't get one: book nothing."""
    return (
        tour["email_needed"]
        and not tour["email"]
        and (tour["no_email"] or tour["email_unclear"] >= MAX_UNCLEAR_EMAIL)
    )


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


def say_type(option: dict) -> str:
    """'a 30 min tour', with its length added when the title doesn't give it."""
    title = option["title"] or "tour"
    minutes = option.get("minutes")
    if minutes and str(minutes) not in title:
        title = f"{title} ({minutes} minutes)"
    return f"{'an' if title[0].lower() in 'aeiou' else 'a'} {title}"


def say_types(options: list[dict]) -> str:
    said = [say_type(o) for o in options]
    return said[0] if len(said) == 1 else f"{', '.join(said[:-1])} or {said[-1]}"


def take_type(tour: dict, value) -> str:
    """Store the kind of tour the caller chose, from the title the model passed (matched
    case-insensitively against the titles, or by its length in minutes). Returns a retry line
    when it matches none or several, "" otherwise; ignored when there is nothing to choose.
    A new kind clears the offered times: Cal.com's free times depend on it."""
    text = " ".join(str(value or "").lower().split())
    options = tour["types"]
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
        if found[0] != tour["type"]:
            tour["type"], tour["offered"], tour["slot"] = found[0], [], ""
        return ""
    tour["type_unclear"] += 1
    return (
        f"NOT ONE OF THE OPTIONS (attempt {tour['type_unclear']} of {MAX_UNCLEAR_TYPE}): ask "
        f"which they'd like: {say_types(options)}. Then call find_tour_slots with tour_type set "
        "to the one they choose."
    )


def type_not_captured(tour: dict) -> bool:
    return not tour["type"] and tour["type_unclear"] >= MAX_UNCLEAR_TYPE


def type_id(tour: dict) -> int | None:
    return tour["type"]["id"] if tour["type"] else None


def load_types(conv, tour: dict) -> bool:
    """With Cal.com, look up once per call whether the caller has a kind of tour to choose.
    False when Cal.com couldn't say (the caller is then put through)."""
    if not tour["email_needed"] or tour["type"] or tour["types"]:
        return True
    try:
        tour["types"] = api_client.event_type_choices(conv)
    except connectors_calendar.CalendarError:
        return False
    return True


def missing(conv, tour: dict) -> str:
    if tour["types"] and not tour["type"]:
        return (
            f"which kind of tour they'd like ({say_types(tour['types'])}), passed to "
            "find_tour_slots as tour_type"
        )
    if not tour["offered"]:
        return "which day suits them for a tour, and morning or afternoon"
    if not tour["slot"]:
        return "whether the offered time suits them"
    if not tour["name"]:
        return "their name"
    if not tour["phone"]:
        return contact.ask_number(conv)
    if tour["email_needed"] and not tour["email"]:
        return (
            "their email address, for the booking confirmation, passed to book_tour written as "
            "an address ('none' if they have none or won't give one)"
        )
    return ""


def question(conv, tour: dict) -> str:
    """'Shall I book a tour for Thursday, November 5th at 3:30pm, on ...', then with Cal.com
    ', with the confirmation to sam dot rivera at gmail dot com'."""
    kind = f", as {say_type(tour['type'])}," if tour["type"] else ""
    q = f"Shall I book a tour{kind} for {say_slot(conv, tour['slot'])}{contact.on_number(tour)}"
    if tour["email_needed"] and tour["email"]:
        q += f", with the confirmation to {say_email(tour['email'])}"
    return q


def fields(conv, tour: dict) -> list[tuple[str, str]]:
    return [
        ("slot", tour["slot"]),
        ("contact", contact.say_contact(tour)),
        ("name", tour["name"]),
        (
            "email",
            say_email(tour["email"]) if tour["email_needed"] and tour["email"] else "",
        ),
        ("tour type", say_type(tour["type"]) if tour["type"] else ""),
    ]


def state(conv) -> str:
    tour = request(conv)
    gap = missing(conv, tour)
    if tour["ref"]:
        nxt = "The tour is booked. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call the matching tour tool with it."
    else:
        nxt = (
            "Wait for the answer to booking the tour. A yes or an acknowledgement ('okay', 'sure') is a "
            "yes: call book_tour with caller_confirmed='true'. A hedge or a question back: "
            "answer or wait, then call book_tour with caller_confirmed='false' and ask the "
            "question it gives."
        )
    lines = [
        f"Task: a tour of the center ({center.TOUR_MINUTES} minutes)",
        "Offered: "
        + (
            " or ".join(say_slot(conv, s) for s in tour["offered"][-2:])
            or "nothing yet"
        ),
        "Picked: " + (say_slot(conv, tour["slot"]) if tour["slot"] else "not yet"),
        "Name: " + (tour["name"] or "not given"),
        "Phone: " + (contact.say_contact(tour) or "not given"),
        ("Email: " + (say_email(tour["email"]) or "not given"))
        if tour["email_needed"]
        else "",
        ("Tour type: " + say_type(tour["type"])) if tour["type"] else "",
        f"Tour: booked ({tour['ref']})" if tour["ref"] else "",
    ]
    return confirm.call_state(lines, nxt)


def next_or_question(conv, tour: dict) -> str:
    save(conv, tour)
    gap = missing(conv, tour)
    if gap:
        return f"Saved. Ask for {gap}.\n\n{state(conv)}"
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, tour))
    extra = changed.get("name", "") if mode == "changes" else ""
    ask = confirm.ask_yes_no(question(conv, tour), extra)
    return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{state(conv)}"
