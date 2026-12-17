"""Visits: a campus tour or a place at an open day. Free times, the readback and the call state.

Tours start at school.TOUR_TIMES on school.TOUR_WEEKDAYS inside the opening hours (with blank
hours the calendar uses hours.DEFAULT_TOUR_HOURS, never spoken); open days run at
school.OPEN_DAY_TIMES on school.OPEN_DAY_WEEKDAYS. Both from tomorrow to four weeks ahead. The
caller hears one free time, and a second only if the first doesn't suit; a visit is booked on a
yes to one question naming the visit, the day and the time.

With Cal.com attached (pre-release and live), for a campus tour: when the school has several
event types the caller chooses one before times are offered, only tour times Cal.com has free
are offered, and the caller's email is asked for last and read back in the booking question.
Open days stay on the visit calendar.
"""

import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    confirm,
    connectors_calendar,
    contact,
    dates,
    hours,
    school,
)

READBACK_KEY = "tour"
ON_YES = "On a yes or an 'okay', call book_tour with caller_confirmed='true'."
MAX_UNCLEAR_EMAIL = 3
MAX_UNCLEAR_TYPE = 3
NO_EMAIL = "none"
# The format check only: the model spells the address (book_tour's email parameter).
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)


@func_description("[UTIL] Visit helpers, not callable directly")
def tours(conv: Conversation):
    return "Visit helpers module."


def fresh() -> dict:
    return {
        "visit": "tour",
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


def on_calcom(conv, tour: dict) -> bool:
    """A campus tour on a call Cal.com books (pre-release or live, attached)."""
    return tour["visit"] == "tour" and api_client.calendar_attached(conv)


def request(conv) -> dict:
    """The visit request. `email_needed`: Cal.com books this tour, so the caller's email is
    asked for (its confirmation goes there); never for an open day, on test calls or without
    Cal.com."""
    tour = conv.state.tour
    tour = {**fresh(), **tour} if isinstance(tour, dict) else fresh()
    tour["email_needed"] = on_calcom(conv, tour)
    return tour


def save(conv, tour: dict) -> None:
    conv.state.tour = tour


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def free_slots(
    conv, visit: str, first: date, last: date, event_type: int | None = None
) -> list[str]:
    """Every free start for this kind of visit between the two days, as 'YYYY-MM-DDTHH:MM'. A
    tour with Cal.com attached: the tour times it has a free slot starting at (it raises
    CalendarError when it can't say); otherwise the visit calendar's."""
    calendar = (
        api_client.free_starts(conv, first, last, event_type)
        if visit == "tour"
        else None
    )
    slots = []
    d = first
    while d <= last:
        if visit == "open_day":
            if d.weekday() in school.OPEN_DAY_WEEKDAYS:
                for hhmm in school.OPEN_DAY_TIMES:
                    slot = f"{d.isoformat()}T{hhmm}"
                    if api_client.visit_slot_free(conv, slot):
                        slots.append(slot)
        elif d.weekday() in school.TOUR_WEEKDAYS:
            shifts = hours.tour_shifts_on(conv, d)
            for hhmm in school.TOUR_TIMES:
                start = _minutes(hhmm)
                fits = any(
                    o <= start and start + school.TOUR_MINUTES <= c for o, c in shifts
                )
                slot = f"{d.isoformat()}T{hhmm}"
                free = slot in calendar if calendar is not None else None
                if free is None:
                    free = api_client.visit_slot_free(conv, slot)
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
    return t + timedelta(days=1), t + timedelta(days=school.VISIT_MAX_DAYS_AHEAD)


def say_slot(conv, slot: str) -> str:
    """'tomorrow at 10am' or 'Thursday, November 5th at 2pm': always with the month, so a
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


def pick(
    conv, visit: str, day: date | None, time_of_day: str, event_type: int | None = None
) -> list[str]:
    """Two times: on the day asked for (matching morning or afternoon when said) first, then
    the nearest after it that matches. Raises CalendarError when Cal.com can't say what is
    free."""
    first, last = window(conv)
    slots = free_slots(conv, visit, first, last, event_type)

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


def label(tour: dict) -> str:
    return "the open day" if tour["visit"] == "open_day" else "a tour"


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
    options = tour["types"] if tour["email_needed"] else []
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
    return (
        tour["email_needed"]
        and not tour["type"]
        and tour["type_unclear"] >= MAX_UNCLEAR_TYPE
    )


def choosing_type(tour: dict) -> bool:
    """The caller still has a kind of tour to choose. Only for a tour Cal.com books: the types
    stay loaded after a switch to an open day, which has no kinds."""
    return tour["email_needed"] and bool(tour["types"]) and not tour["type"]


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
    if choosing_type(tour):
        return (
            f"which kind of tour they'd like ({say_types(tour['types'])}), passed to "
            "find_tour_slots as tour_type"
        )
    if not tour["offered"]:
        if tour["visit"] == "open_day":
            return "which open day suits them"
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
    """'Shall I book a campus tour for Thursday, November 5th at 2pm, on ...', then with Cal.com
    ', with the confirmation to sam dot rivera at gmail dot com'."""
    what = school.VISITS[tour["visit"]]
    kind = f", as {say_type(tour['type'])}," if tour["type"] else ""
    q = f"Shall I book {what}{kind} for {say_slot(conv, tour['slot'])}{contact.on_number(tour)}"
    if tour["email_needed"] and tour["email"]:
        q += f", with the confirmation to {say_email(tour['email'])}"
    return q


def fields(conv, tour: dict) -> list[tuple[str, str]]:
    return [
        ("visit", tour["visit"]),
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
        nxt = "The visit is booked. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call the matching visit tool with it."
    else:
        nxt = (
            "Wait for the answer to booking the visit. A yes or an 'okay' is a yes. A hedge or a "
            "question back: answer it, then call book_tour with caller_confirmed='false' and ask "
            "the question it gives."
        )
    lines = [
        f"Task: {school.VISITS[tour['visit']]}",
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
        f"Visit: booked ({tour['ref']})" if tour["ref"] else "",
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


def offer(conv, tour: dict, picked: list[str], note: str = "") -> str:
    """Offer the first free time (a second only if it doesn't suit), and remember both."""
    tour["offered"] = list(dict.fromkeys(tour["offered"] + picked))
    tour["slot"] = ""
    save(conv, tour)
    second = (
        f" Only if that doesn't suit, offer {say_slot(conv, picked[1])} (id {picked[1]})."
        if len(picked) > 1
        else ""
    )
    return (
        f"{note}Offer {say_slot(conv, picked[0])} and ask if it suits (id {picked[0]}).{second} "
        "When they pick one, call book_tour with its id and caller_confirmed='false': a yes to "
        "the time is not the yes to the booking question, which book_tour gives you next."
        f"\n\n{state(conv)}"
    )


def say_length(minutes: int) -> str:
    """'about 45 minutes', 'about two hours'."""
    hours, rest = divmod(minutes, 60)
    words = {1: "an hour", 2: "two hours", 3: "three hours", 4: "four hours"}
    if rest or hours not in words:
        return f"about {minutes} minutes"
    return f"about {words[hours]}"
