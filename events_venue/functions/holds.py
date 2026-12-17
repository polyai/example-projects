"""New event inquiries and tentative holds: the rules, the readback and the call-state block.

A caller planning an event gives what it is, the date and the guest count. The date is checked
here against the booking window (functions/policy.py), the spaces' capacity (functions/venue.py)
and the calendar; the reply gives the space, or the nearest free dates on the same weekday. It
never quotes a price. A tentative hold (policy_hold_days long) needs a name and a number and the
caller agreeing to one question naming the space and the date. One hold per caller. The flow's tools (flows/event_hold), start_event_inquiry and
record_discount_request share these helpers.
"""

from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, contact, dates, policy, venue

READBACK_KEY = "hold"
ON_YES = "When the caller agrees (a yes or an 'okay'), call place_hold with caller_confirmed='true'."


@func_description("[UTIL] Event inquiry and hold helpers, not callable directly")
def holds(conv: Conversation):
    return "Event hold helpers module."


def fresh() -> dict:
    return {
        "event_type": "",
        "date": "",
        "guests": 0,
        "budget": "",
        "space": "",
        "status": "",  # "" not checked, open, taken, refused
        "result": "",  # what the last check said, for the call state
        "alternatives": [],
        "result_new": False,
        "wants_hold": False,
        "ref": "",
        **contact.fresh(),
    }


def request(conv) -> dict:
    req = conv.state.hold
    return {**fresh(), **req} if isinstance(req, dict) else fresh()


def save(conv, req: dict) -> None:
    conv.state.hold = req


def event_type(value) -> str:
    """The event type the model passed, if it is one of venue.EVENT_TYPES (any case); ""
    otherwise."""
    text = str(value or "").strip().lower()
    return text if text in venue.EVENT_TYPES else ""


def _alternatives(conv, space: str, day) -> list:
    """The nearest free dates on the same weekday, one before and one after."""
    t = dates.today(conv)
    first, last = (
        t + timedelta(days=policy.min_notice_days(conv)),
        venue.add_months(t, policy.horizon_months(conv)),
    )
    found = []
    for step in (-7, 7):
        d = day + timedelta(days=step)
        while first <= d <= last:
            if api_client.space_free(conv, space, d):
                found.append(d)
                break
            d += timedelta(days=step)
    return sorted(found)


def check(conv, req: dict) -> None:
    """Check the date once the event type, date and guest count are known."""
    if not (req["event_type"] and req["date"] and req["guests"]):
        req["status"], req["result"] = "", ""
        return
    day = dates.iso(req["date"])
    t = dates.today(conv)
    req["result_new"] = True  # told once, by the next_or_question that follows
    req["alternatives"] = []
    said = dates.say_date(conv, day)
    notice, months = policy.min_notice_days(conv), policy.horizon_months(conv)
    if day < t + timedelta(days=notice):
        req["status"], req["result"] = (
            "refused",
            (
                f"{said} is less than {policy.say_days(notice)} away, so it can't be checked or "
                "held on this call. Say so and offer to take a message for the events team (call "
                "start_message with topic='new_event')."
            ),
        )
        return
    if day > venue.add_months(t, months):
        req["status"], req["result"] = (
            "refused",
            (
                f"{said} is more than {policy.say_months(months)} ahead, past the bookable "
                "calendar. Say so and offer to take a message for the events team (call "
                "start_message with topic='new_event')."
            ),
        )
        return
    biggest = venue.largest(conv)
    most = venue.capacity(conv, biggest)
    if most and req["guests"] > most:
        req["status"], req["result"] = (
            "refused",
            (
                f"{req['guests']} guests is more than our largest space holds "
                f"({venue.label(conv, biggest)}, up to {most}). Say so kindly and offer to take a "
                "message for the events team (call start_message with topic='new_event')."
            ),
        )
        return
    space = venue.space_for(conv, req["guests"])
    req["space"] = space
    where = venue.label(conv, space)
    if api_client.space_free(conv, space, day):
        req["status"] = "open"
        req["result"] = (
            f"{said} is available"
            + (f", in {where}" if space != venue.WHOLE_VENUE else "")
            + ". Never quote a price yourself: rates only from what you know about the venue."
        )
        return
    req["status"] = "taken"
    alts = _alternatives(conv, space, day)
    req["alternatives"] = [a.isoformat() for a in alts]
    if not alts:
        req["result"] = (
            f"{said} is taken at {where}, and no nearby {day.strftime('%A')} is free. Say so and "
            "offer to take a message for the events team."
        )
        return
    req["result"] = (
        f"{said} is already taken at {where}. The nearest free {day.strftime('%A')}s are "
        + " and ".join(dates.say_date(conv, a) for a in alts)
        + ". Offer only those; when the caller picks one, call update_event_request with it."
    )


def missing(conv, req: dict) -> str:
    if not req["event_type"]:
        return "what they're planning (the kind of event)"
    if not req["date"]:
        return "the date of the event"
    if not req["guests"]:
        return "how many guests they expect"
    if req["status"] != "open" or not req["wants_hold"]:
        return ""
    if not req["name"]:
        return "their name"
    if not req["phone"]:
        return contact.ask_number(conv)
    return ""


def question(conv, req: dict) -> str:
    """'Shall I place a seven-day hold on the Garden Room for Saturday, May 22nd, 2027'."""
    day = dates.iso(req["date"])
    return (
        f"Shall I place a {hold_length(conv)} hold on {venue.label(conv, req['space'])} for "
        f"{dates.short_date(conv, day)}{contact.on_number(req)}"
    )


def hold_length(conv) -> str:
    """'seven-day', 'two-week'."""
    return (
        policy.say_days(policy.hold_days(conv))
        .replace(" days", "-day")
        .replace(" day", "-day")
        .replace(" weeks", "-week")
    )


def fields(conv, req: dict) -> list[tuple[str, str]]:
    return [
        ("space", venue.label(conv, req["space"])),
        ("date", req["date"]),
        ("contact", contact.say_contact(req)),
        ("name", req["name"]),
        ("guests", f"{req['guests']} guests" if req["guests"] else ""),
        ("event", req["event_type"]),
    ]


def state(conv) -> str:
    req = request(conv)
    gap = missing(conv, req)
    if req["ref"]:
        nxt = "The hold is placed. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call the matching event tool with it."
    elif req["status"] != "open":
        nxt = "Relay the date check above, then follow it."
    elif not req["wants_hold"]:
        nxt = (
            f"Ask whether they'd like a {hold_length(conv)} hold on the date, or a tour of the venue "
            "first. For a hold, call place_hold with what they've given; for a tour, call start_tour."
        )
    else:
        nxt = (
            "Wait for the answer to placing the hold. A yes or an 'okay' is agreement. 'Hmm' or a question back: call "
            "place_hold with caller_confirmed='false' and ask the question it gives."
        )
    day = dates.iso(req["date"])
    lines = [
        f"Task: a new event inquiry and a {hold_length(conv)} tentative hold (a hold is not a booking)",
        "Event: " + (req["event_type"] or "not given"),
        "Date: " + (dates.say_date(conv, day) if day else "not given"),
        "Guests: " + (str(req["guests"]) if req["guests"] else "not given"),
        "Budget: " + (req["budget"] or "not given (optional, ask once)"),
        "Date check: " + (req["result"] or "not checked yet"),
        "Name: " + (req["name"] or "not given"),
        "Phone: " + (contact.say_contact(req) or "not given"),
        f"Hold: placed ({req['ref']})" if req["ref"] else "",
    ]
    return confirm.call_state(lines, nxt)


def next_or_question(conv, req: dict) -> str:
    """What to say next: the date check, a missing detail, the hold-or-tour offer, or the
    yes-or-no question that places the hold. The question is asked again after a correction,
    led by any changed detail it doesn't name."""
    fresh_check = bool(req["status"] and req.get("result_new"))
    req["result_new"] = False
    save(conv, req)
    said = f"Tell the caller: {req['result']} " if fresh_check else ""
    gap = missing(conv, req)
    if gap:
        if req["wants_hold"] and req["status"] == "open":
            return (
                f"{said}Saved. If the caller has already given their name or number, call "
                f"place_hold with them now (caller_confirmed='false'); otherwise ask for {gap}. "
                f"Don't ask whether they want the hold: they've asked.\n\n{state(conv)}"
            )
        return f"{said}Saved. Ask for {gap}.\n\n{state(conv)}"
    if req["status"] != "open":
        return f"Tell the caller: {req['result']}\n\n{state(conv)}"
    if not req["wants_hold"]:
        return f"{said}\n\n{state(conv)}".lstrip()
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, req))
    extra = (
        "; ".join(v for k, v in changed.items() if k in ("name", "guests", "event"))
        if mode == "changes"
        else ""
    )
    lead = f"Say first: {req['result']}" if fresh_check else ""
    ask = confirm.ask_yes_no(question(conv, req), extra, lead)
    save(conv, req)
    return f"NOT PLACED YET. {ask} {ON_YES}\n\n{state(conv)}"
