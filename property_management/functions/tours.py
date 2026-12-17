"""Tours: free times, the readback and the call-state block.

Tours start on the hour and half hour while the leasing office is open, from an hour from now
up to two weeks ahead; the last one starts an hour before closing. With blank hours the tour
calendar uses hours.DEFAULT_TOUR_HOURS, never spoken. The caller hears two free times at once
and picks one; a tour is booked once the caller agrees to one question naming the day and time.
"""

from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, contact, dates, homes, hours, policy

READBACK_KEY = "tour"
ON_YES = "When the caller agrees (a yes or an 'okay'), call book_tour with caller_confirmed='true'."


@func_description("[UTIL] Tour helpers, not callable directly")
def tours(conv: Conversation):
    return "Tour helpers module."


def fresh() -> dict:
    return {"offered": [], "slot": "", "ref": "", **contact.fresh()}


def request(conv) -> dict:
    tour = conv.state.tour
    return {**fresh(), **tour} if isinstance(tour, dict) else fresh()


def save(conv, tour: dict) -> None:
    conv.state.tour = tour


def window(conv) -> tuple[date, date]:
    t = dates.today(conv)
    return t, t + timedelta(days=policy.tour_horizon_days(conv))


def free_slots(conv, first: date, last: date) -> list[str]:
    """Every free tour start between the two days, as 'YYYY-MM-DDTHH:MM'."""
    earliest = dates.now(conv) + timedelta(minutes=homes.TOUR_LEAD_MINUTES)
    slots = []
    d = first
    while d <= last:
        for open_min, close_min in hours.tour_shifts_on(conv, d):
            start = -(-open_min // homes.TOUR_STEP_MINUTES) * homes.TOUR_STEP_MINUTES
            while (
                start + homes.TOUR_LAST_START_BEFORE_CLOSE <= close_min
                and start < 24 * 60
            ):
                moment = datetime.combine(d, datetime.min.time()) + timedelta(
                    minutes=start
                )
                slot = moment.strftime("%Y-%m-%dT%H:%M")
                if moment >= earliest and api_client.tour_slot_free(conv, slot):
                    slots.append(slot)
                start += homes.TOUR_STEP_MINUTES
        d += timedelta(days=1)
    return sorted(set(slots))


def say_day(conv, slot: str) -> str:
    """'today', 'tomorrow, Thursday, November 5th' or 'Friday, November 6th': always with the
    month past today, so a weekday and a day number alone can't be taken for another month."""
    day = date.fromisoformat(slot[:10])
    ahead = (day - dates.today(conv)).days
    if ahead == 0:
        return "today"
    return ("tomorrow, " if ahead == 1 else "") + dates.say_date(conv, day)


def say_slot(conv, slot: str) -> str:
    """'today at 4pm' or 'Thursday, November 5th at 2pm'."""
    return f"{say_day(conv, slot)} at {hours.say_hhmm(slot[11:16])}"


def say_offer(conv, slots: list[str]) -> str:
    """'Thursday, November 5th at 2pm or 3pm', or two days in full."""
    if len(slots) == 2 and slots[0][:10] == slots[1][:10]:
        return f"{say_slot(conv, slots[0])} or {hours.say_hhmm(slots[1][11:16])}"
    return " or ".join(say_slot(conv, s) for s in slots)


def parse_time(text) -> int | None:
    """Minutes after midnight for the model's HH:MM ('16:00'); None for anything else."""
    at = dates.hhmm(text)
    return None if at is None else at.hour * 60 + at.minute


def check_when(value) -> str:
    """What to pass instead when `time_of_day` isn't a time of day or HH:MM; "" when it is."""
    if dates.blank(value) or dates.time_of_day(value) or parse_time(value) is not None:
        return ""
    return (
        "time_of_day must be 'morning', 'afternoon', 'evening', 'any' or a time as 24-hour HH:MM "
        "(4pm is 16:00). If the caller didn't say am or pm and it isn't clear, ask them, then "
        "call again."
    )


def matches(slot: str, time_of_day: str) -> bool:
    tod = dates.time_of_day(time_of_day) or ""
    hhmm = slot[11:16]
    if tod == "morning":
        return hhmm < "12:00"
    if tod == "afternoon":
        return "12:00" <= hhmm < "17:00"
    if tod == "evening":
        return hhmm >= "17:00"
    return True


def pick(conv, day: date | None, time_of_day: str) -> list[str]:
    """Two times to offer: the first free one on the day asked for (at the time of day asked
    for, else any time that day), then the next one at least an hour later; with nothing that
    day, the nearest days."""
    first, last = window(conv)
    slots = free_slots(conv, first, last)
    start = day.isoformat() if day else first.isoformat()
    ordered = [s for s in slots if s >= start]
    on_day = [s for s in ordered if s.startswith(start)] if day else []
    wanted = parse_time(time_of_day)
    if wanted is not None:
        # A time asked for: the nearest free time that day, then the next an hour on.
        on_day.sort(key=lambda s: (abs(int(s[11:13]) * 60 + int(s[14:16]) - wanted), s))
    ranked = [s for s in on_day if matches(s, time_of_day)]
    ranked += [s for s in on_day if s not in ranked]
    ranked += [s for s in ordered if s not in ranked and matches(s, time_of_day)]
    ranked += [s for s in ordered if s not in ranked]
    if not ranked:
        return []
    one = ranked[0]
    later = datetime.fromisoformat(one) + timedelta(minutes=60)
    two = next((s for s in ranked[1:] if datetime.fromisoformat(s) >= later), "")
    two = two or next((s for s in ranked[1:]), "")
    return sorted(s for s in (one, two) if s)


def match_slot(tour: dict, value) -> str:
    """The offered slot the caller picked: its id, or an HH:MM that only one of the last two
    offers has. '' when it matches no offer."""
    text = str(value or "").strip()
    if text in tour["offered"]:
        return text
    hits = [s for s in tour["offered"][-2:] if text == s[11:16]]
    return hits[0] if len(hits) == 1 else ""


def missing(conv, tour: dict) -> str:
    if not tour["offered"]:
        return "which day suits them for a tour, and morning or afternoon"
    if not tour["slot"]:
        return "which of the offered times they'd like"
    if not tour["name"]:
        return "their name"
    if not tour["phone"]:
        return contact.ask_number(conv)
    return ""


def plan(conv) -> str:
    """'a one-bedroom' when the caller said which size of home they want to see, else ''."""
    prospect = conv.state.prospect if isinstance(conv.state.prospect, dict) else {}
    label = homes.label(prospect.get("floor_plan", ""))
    return f"a {label}" if label else ""


def question(conv, tour: dict) -> str:
    """'Shall I book a tour of a one-bedroom for Thursday, November 5th at 2pm, on ...'."""
    of = f" of {plan(conv)}" if plan(conv) else ""
    return f"Shall I book a tour{of} for {say_slot(conv, tour['slot'])}{contact.on_number(tour)}"


def fields(conv, tour: dict) -> list[tuple[str, str]]:
    return [
        ("slot", tour["slot"]),
        ("contact", contact.say_contact(tour)),
        ("name", tour["name"]),
        ("plan", plan(conv)),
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
            "Wait for the answer to booking the tour. A yes or an 'okay' is agreement. 'Hmm' or a question back: call "
            "book_tour with caller_confirmed='false' and ask the question it gives."
        )
    lines = [
        "Task: a tour of the community",
        "Offered: " + (say_offer(conv, tour["offered"][-2:]) or "nothing yet"),
        "Picked: " + (say_slot(conv, tour["slot"]) if tour["slot"] else "not yet"),
        "Name: " + (tour["name"] or "not given"),
        "Phone: " + (contact.say_contact(tour) or "not given"),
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
