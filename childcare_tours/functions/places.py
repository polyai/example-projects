"""A place for a child and the waitlist: the rules, the readback and the call-state block.

A parent gives the child's birth or due date, the month they'd like to start and full or part
time. The room is the child's age on the first day of the start month, decided here, never by
the model. The reply gives the room, the weekly fee and whether a place is open. With no place,
the family can join the waitlist on a yes to one question naming the child, the room, the
schedule and the month. The flow's tools (flows/place_inquiry), start_place_inquiry and
start_tour share these helpers.
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, center, confirm, contact, dates

READBACK_KEY = "waitlist"
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call add_to_waitlist with "
    "caller_confirmed='true'."
)


@func_description("[UTIL] Place and waitlist helpers, not callable directly")
def places(conv: Conversation):
    return "Place and waitlist helpers module."


def fresh() -> dict:
    return {
        "birth": "",
        "start": "",
        "schedule": "",
        "asked_room": "",
        "room": "",
        "status": "",  # "" not checked, open, none, refused
        "result": "",  # what the last check said, for the call state
        "result_new": False,
        "wants_tour": False,
        "wants_waitlist": False,
        "child": "",
        "child_asked": False,
        "ref": "",
        **contact.fresh(),
    }


def request(conv) -> dict:
    req = conv.state.place
    return {**fresh(), **req} if isinstance(req, dict) else fresh()


def save(conv, req: dict) -> None:
    conv.state.place = req


def checked(conv) -> bool:
    return bool(request(conv)["status"])


def _check(conv, req: dict) -> None:
    birth, start = dates.iso(req["birth"]), center.month(req["start"])
    sched = req["schedule"]
    req["result_new"] = True  # told once, by the next_or_question that follows
    req["room"] = ""
    today = dates.today(conv)
    if start < center.month(today.isoformat()):
        req["status"], req["result"] = (
            "refused",
            f"{center.say_month(start)} has passed. Ask which month they'd like to start.",
        )
        return
    if start > center.add_months(
        center.month(today.isoformat()), center.MAX_START_MONTHS_AHEAD
    ):
        req["status"], req["result"] = (
            "refused",
            (
                f"{center.say_month(start)} is more than two years ahead, too far to check. Say "
                "so, and offer the waitlist information or a tour."
            ),
        )
        return
    room, reason = center.room_for(birth, start)
    if reason == "too_young":
        earliest = center.say_month(center.earliest_start(birth))
        req["status"], req["result"] = (
            "refused",
            (
                f"A child must be six weeks old to start, so the earliest start month is "
                f"{earliest}. Ask if they'd like to check {earliest} instead."
            ),
        )
        return
    if reason == "too_old":
        req["status"], req["result"] = (
            "refused",
            (
                "The center takes children up to age five, so there's no place for a child who is "
                f"five or older by {center.say_month(start)}. Say so kindly. Offer nothing else "
                "for this child."
            ),
        )
        return
    req["room"] = room
    info = center.ROOMS[room]
    note = ""
    if req["asked_room"] and req["asked_room"] != room:
        note = (
            f"By {center.say_month(start)} the child would be in {info['label']}, not "
            f"{center.label(req['asked_room'])}. "
        )
    words = center.SCHEDULES[sched]
    if sched == "part_time" and info["part_time"] is None:
        req["status"], req["result"] = (
            "refused",
            (
                f"{note}{info['label']} is full time only; full time is "
                f"{center.money(info['full_time'])}. Ask if full time would work."
            ),
        )
        return
    fee = center.money(center.fee(room, sched))
    if api_client.place_open(conv, room, sched, start):
        req["status"] = "open"
        req["result"] = (
            f"{note}{info['label']} has a {words} place from {center.say_month(start)}, at "
            f"{fee}. A place is held only at enrollment, so no waitlist is needed."
        )
        return
    req["status"] = "none"
    req["result"] = (
        f"{note}{info['label']} has no {words} place for {center.say_month(start)}. The {words} "
        f"fee is {fee}. Keep their {words} choice; never say a {words} place is available."
    )


def check(conv, req: dict) -> None:
    """Check once the birth or due date, the start month and the schedule are known."""
    if not (req["birth"] and req["start"] and req["schedule"]):
        req["status"], req["result"], req["room"] = "", "", ""
        return
    _check(conv, req)


def missing(conv, req: dict) -> str:
    if not req["birth"]:
        return "the child's birth date, or the due date for a baby on the way"
    if not req["start"]:
        return "the month they'd like the child to start"
    if not req["schedule"]:
        return f"full time or part time (part time is {center.PART_TIME_DAYS})"
    if req["status"] != "none" or not req["wants_waitlist"]:
        return ""
    if not req["name"]:
        return "the parent's name"
    if not req["phone"]:
        return contact.ask_number(conv)
    if not req["child"] and not req["child_asked"]:
        return "the child's first name (fine if there isn't one yet)"
    return ""


def who(conv, req: dict) -> str:
    if req["child"]:
        return req["child"]
    birth = dates.iso(req["birth"])
    return "your baby" if birth and birth > dates.today(conv) else "your child"


def question(conv, req: dict) -> str:
    """'Shall I add Mia to the full-time Toddlers waitlist for January 2027, on ...'."""
    start = center.month(req["start"])
    return (
        f"Shall I add {who(conv, req)} to the {center.SCHEDULES[req['schedule']]} "
        f"{center.label(req['room'])} waitlist for {center.say_month(start)}"
        f"{contact.on_number(req)}"
    )


def fields(conv, req: dict) -> list[tuple[str, str]]:
    return [
        ("room", center.label(req["room"])),
        ("schedule", req["schedule"]),
        ("start", req["start"]),
        ("contact", contact.say_contact(req)),
        ("child", req["child"]),
        ("name", req["name"]),
    ]


def _offer(req: dict) -> str:
    if req["status"] == "open":
        if req["wants_tour"]:
            return "Then call start_tour to book their tour."
        return "Then offer a tour (call start_tour if they'd like one)."
    if req["status"] == "none":
        if req["wants_tour"]:
            return "Then call start_tour to book their tour; offer the waitlist after the tour."
        if req["wants_waitlist"]:
            return (
                "They want the waitlist: call add_to_waitlist with what they've given."
            )
        return (
            "Then offer the waitlist and a tour. For the waitlist, call add_to_waitlist; for a "
            "tour, call start_tour."
        )
    return ""


def state(conv) -> str:
    req = request(conv)
    gap = missing(conv, req)
    if req["ref"]:
        nxt = "They're on the waitlist. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call the matching place tool with it."
    elif req["status"] == "refused":
        nxt = "Relay the check above, then follow it."
    elif req["status"] == "open" or not req["wants_waitlist"]:
        nxt = "Relay the check above. " + _offer(req)
    else:
        nxt = (
            "Wait for the answer to joining the waitlist. A yes or an acknowledgement ('okay', 'sure') is a "
            "yes: call add_to_waitlist with caller_confirmed='true'. A hedge or a question back: "
            "answer or wait, then call add_to_waitlist with caller_confirmed='false' and ask the "
            "question it gives."
        )
    birth, start = dates.iso(req["birth"]), center.month(req["start"])
    lines = [
        "Task: a place for a child, and the waitlist when there's none (never promise a place)",
        "Birth or due date: " + (dates.say_date(conv, birth) if birth else "not given"),
        "Start month: " + (center.say_month(start) if start else "not given"),
        "Schedule: " + (center.SCHEDULES.get(req["schedule"], "") or "not given"),
        "Room: " + (center.label(req["room"]) or "not decided"),
        "Check: " + (req["result"] or "not checked yet"),
        "Parent: " + (req["name"] or "not given"),
        "Phone: " + (contact.say_contact(req) or "not given"),
        "Child's name: " + (req["child"] or "not given"),
        f"Waitlist: added ({req['ref']})" if req["ref"] else "",
    ]
    return confirm.call_state(lines, nxt)


def next_or_question(conv, req: dict) -> str:
    """What to say next: the check, a missing detail, the offer, or the question
    that adds the child to the waitlist, asked again after a correction."""
    fresh_check = bool(req["status"] and req.get("result_new"))
    req["result_new"] = False
    save(conv, req)
    said = f"Tell the caller: {req['result']} " if fresh_check else ""
    gap = missing(conv, req)
    if gap:
        if req["wants_waitlist"] and req["status"] == "none":
            return (
                f"{said}Saved. If the caller has already given their name, number or the child's "
                f"name, call add_to_waitlist with them now (caller_confirmed='false'); otherwise "
                f"ask for {gap}. Don't ask whether they want the waitlist: they've asked."
                f"\n\n{state(conv)}"
            )
        return f"{said}Saved. Ask for {gap}.\n\n{state(conv)}"
    if req["status"] == "refused":
        return f"Tell the caller: {req['result']}\n\n{state(conv)}"
    if req["status"] == "open" or not req["wants_waitlist"]:
        return f"{said}{_offer(req)}\n\n{state(conv)}".lstrip()
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, req))
    extra = (
        "; ".join(v for k, v in changed.items() if k == "name")
        if mode == "changes"
        else ""
    )
    lead = f"Say first: {req['result']}" if fresh_check else ""
    ask = confirm.ask_yes_no(question(conv, req), extra, lead)
    save(conv, req)
    return f"NOT ADDED YET. {ask} {ON_YES}\n\n{state(conv)}"
