"""The class booking task, shared by start_booking, the Book Class tools and verify_caller.

A booking is either a member's (lax ID&V first: their plan decides which classes they can
book, and their name and number come from the record) or a non-member's trial class
(name and number, one trial class per number, never a number that's on a membership).
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, gym, hours, idnv

READBACK_KEY = "class_booking"
MAX_UNCLEAR_PHONE = 3
ON_YES = "On a yes or an acknowledgement ('okay', 'sure'), call book_class with caller_confirmed='true'."
# The details the booking question names. A number the caller gave is in it (their only chance
# to catch a misheard digit); the calling number and a member's number on file aren't read out.
QUESTION_FIELDS = ("class", "when", "name", "contact")


@func_description("[UTIL] Class booking helpers, not callable directly")
def booking(conv: Conversation):
    return "Class booking helpers module."


def booking_request(conv) -> dict:
    req = conv.state.booking
    if not isinstance(req, dict):
        req = {
            "class_type": "",
            "days": [],  # [from, to] as YYYY-MM-DD; [] for any day
            "wanted": [],  # ['part', 'morning'] or ['exact', 'HH:MM']; [] for any time
            "offer": None,
            "offer_said": None,
            "declined": [],
            "member": "",  # yes | no | "" (not said)
            "name": "",
            "phone": "",
            "phone_source": "",  # given | caller_id | record
            "phone_unclear": 0,
        }
    return dict(req)


def save(conv, req: dict) -> None:
    conv.state.booking = req


def is_member_booking(conv, req: dict) -> bool:
    return idnv.is_verified(conv) or req["member"] == "yes"


def plan(conv) -> str:
    member = idnv.customer(conv)
    return (member or {}).get("plan", "")


def contact_text(req: dict) -> str:
    if not req["phone"]:
        return ""
    if req["phone_source"] == "caller_id":
        return "the number they're calling from"
    if req["phone_source"] == "record":
        return "the number on their membership"
    return idnv.spell_phone(req["phone"])


def class_words(conv, req: dict) -> str:
    """'yoga' for a member, 'a trial yoga class' for a first class."""
    if is_member_booking(conv, req):
        return req["class_type"]
    return f"a trial {req['class_type']} class"


def booking_fields(conv, req: dict) -> list[tuple[str, str]]:
    offer = req.get("offer") or {}
    return [
        ("class", class_words(conv, req) if req["class_type"] else ""),
        ("when", gym.say_when(conv, offer["date"], offer["time"]) if offer else ""),
        ("name", "" if idnv.is_verified(conv) else req["name"]),
        ("contact", "" if idnv.is_verified(conv) else contact_text(req)),
    ]


def book_question(conv, req: dict) -> str:
    """'Shall I book you into spin on Monday the 2nd at 6am' (a member), or 'Shall I book a
    trial yoga class on Sunday the 1st at 10am, under Olivia Grant, on three zero three, five
    five five, zero one three five' (a first class)."""
    offer = req["offer"]
    when = gym.short_when(conv, offer["date"], offer["time"])
    if is_member_booking(conv, req):
        return f"Shall I book you into {req['class_type']} {when}"
    question = (
        f"Shall I book a trial {req['class_type']} class {when}, under {req['name']}"
    )
    if req["phone"] and req["phone_source"] == "given":
        question += f", on {idnv.spell_phone(req['phone'])}"
    return question


def confirm_booking(conv, req: dict, lead: str = "") -> str:
    """Record what the caller is about to hear and return the question, led by
    any note for the caller (lead)."""
    changed, mode = gym.readback_changes(conv, READBACK_KEY, booking_fields(conv, req))
    extra = (
        [v for k, v in changed.items() if k not in QUESTION_FIELDS]
        if mode == "changes"
        else []
    )
    return gym.ask_yes_no(book_question(conv, req), "; ".join(extra), lead=lead)


def missing_details(conv, req: dict) -> str:
    if is_member_booking(conv, req):
        return ""
    if not req["member"]:
        return "whether they're a member with us (is_member)"
    if not req["name"]:
        return "their first and last name"
    if not req["phone"]:
        return "the best phone number to reach them"
    return ""


def next_step(conv, req: dict) -> str:
    if not req["class_type"]:
        return "Ask whether they'd like spin or yoga, then call find_class with it."
    if not req.get("offer"):
        return "Call find_class to find a class to offer."
    missing = missing_details(conv, req)
    if missing:
        return f"Ask for {missing}, then call update_booking_details with it."
    return (
        "Wait for the answer to booking it, or a change. A yes or an acknowledgement ('okay', 'sure') is a yes: "
        "call book_class with caller_confirmed='true'. A hedge or a question back: answer "
        "or wait, then call book_class with caller_confirmed='false' and ask the question "
        "it gives."
    )


def asked_text(conv, req: dict) -> str:
    """'Friday, October 16th, morning' from the saved preference; '' for any time."""
    parts = []
    if req["days"]:
        first, last = req["days"]
        parts.append(gym.say_date(conv, first))
        if last != first:
            parts[-1] += f" to {gym.say_date(conv, last)}"
    if req["wanted"]:
        kind, value = req["wanted"]
        parts.append(value if kind == "part" else f"at {hours.say_time(value)}")
    return ", ".join(parts)


def request_state(conv) -> str:
    req = booking_request(conv)
    offer = req.get("offer")
    member = (
        "yes (verified)"
        if idnv.is_verified(conv)
        else {"yes": "yes", "no": "no, a trial class"}.get(
            req["member"], "not asked yet"
        )
    )
    lines = [
        "Task: book a class",
        "Class: " + (req["class_type"] or "not given"),
        "Asked for: " + (asked_text(conv, req) or "soonest"),
        "Offered: "
        + (
            gym.say_when(conv, offer["date"], offer["time"]) if offer else "nothing yet"
        ),
        f"Member: {member}",
    ]
    if not idnv.is_verified(conv):
        lines += [
            "Name: " + (req["name"] or "not given"),
            "Contact number: " + (contact_text(req) or "not given"),
        ]
    return gym.call_state(conv, lines, next_step(conv, req))


def _use_record(conv, req: dict) -> None:
    """A verified member: the name and number come from their membership."""
    member = idnv.customer(conv)
    if not member:
        return
    req["member"] = "yes"
    req["name"] = f"{member['first_name']} {member['last_name']}".strip()
    req["phone"], req["phone_source"] = member["phone"], "record"


def advance(conv, req: dict, notes: list[str], search: bool) -> str | dict:
    """Shared by find_class, update_booking_details and the return from verify_caller: verify
    a member, find a class, ask for what's missing, or give the question. A member
    just verified hears the thanks first."""
    return _advance(conv, req, notes, search)


def _advance(conv, req: dict, notes: list[str], search: bool) -> str | dict:
    was_member_plan = plan(conv)
    _use_record(conv, req)
    if idnv.is_verified(conv) and not req.get("told_found"):
        # A member found from the caller ID hears that, so they know who they're booking as.
        req["told_found"] = True
        if idnv.state(conv).get("method") == "caller_id":
            notes.insert(0, "Say in a few words that you've found their membership.")
    if req["member"] == "yes" and not idnv.is_verified(conv):
        save(conv, req)
        if idnv.has_failed(conv):
            req["member"] = ""
            save(conv, req)
            return (
                "The caller couldn't be verified as a member, so you can't book on a membership. "
                "Offer a trial class as a new visitor instead.\n\n"
                + request_state(conv)
            )
        gate = idnv.require(conv, "book_class")
        return f"Say you'll just find their membership first. {gate}"

    if not req["class_type"]:
        save(conv, req)
        return (
            "Ask whether they'd like spin or yoga, then call find_class with it."
            f"\n\n{request_state(conv)}"
        )
    if req["class_type"] not in gym.CLASS_TYPES:
        req["class_type"] = ""
        save(conv, req)
        return (
            f"This call can only book {' or '.join(gym.CLASS_TYPES)} classes; whether we run "
            "that class comes only from the knowledge base. Say so, and ask if they'd like one of "
            f"those.\n\n{request_state(conv)}"
        )

    if search or not req["offer"] or plan(conv) != was_member_plan:
        slot, note = gym.find_class(
            conv,
            req["class_type"],
            req["days"],
            req["wanted"],
            req["declined"],
            plan(conv),
        )
        if note:
            notes.append(note)
        req["offer"] = slot
        save(conv, req)
        if not slot:
            return " ".join(notes) + f"\n\n{request_state(conv)}"
        conv.write_metric("CLASS_OFFERED")
    save(conv, req)
    return offer_or_question(conv, req, " ".join(notes))


def offer_or_question(conv, req: dict, note: str = "") -> str:
    """Once a class is offered: ask for the detail still missing, or give the
    question to book it."""
    calling = conv.state.caller_phone or ""
    if (
        req["member"] == "no"
        and req["name"]
        and not req["phone"]
        and idnv.is_valid_phone(calling)
    ):
        req["phone"], req["phone_source"] = calling, "caller_id"
        save(conv, req)
    if req["member"] == "no" and req["phone"]:
        blocked = trial_blocked(conv, req)
        if blocked:
            return f"{blocked}\n\n{request_state(conv)}"
    missing = missing_details(conv, req)
    if missing:
        ask = f"ask for {missing}, and call update_booking_details with it."
        if req.get("offer_said") == req["offer"] and not note:
            return f"Now {ask}\n\n{request_state(conv)}"
        req["offer_said"] = req["offer"]
        save(conv, req)
        offer = req["offer"]
        when = gym.short_when(conv, offer["date"], offer["time"])
        return (
            f"{note} Tell the caller there's {req['class_type']} {when}, in one short sentence. "
            f"Then {ask}\n\n{request_state(conv)}"
        ).strip()
    confirm = confirm_booking(conv, req, lead=note)
    return f"{confirm} {ON_YES}\n\n{request_state(conv)}"


def trial_blocked(conv, req: dict) -> str:
    """Why a trial class can't go on this number, or ''."""
    if api_client.find_members_by_phone(conv, req["phone"]):
        req["phone"], req["phone_source"] = "", ""
        req["member"] = ""
        save(conv, req)
        return (
            "That number is on a membership with us, so a trial class can't go on it. Ask "
            "if they're a member: if yes, call update_booking_details with is_member='yes'; if "
            "not, ask for another number."
        )
    if api_client.trial_used(conv, req["phone"]):
        req["phone"], req["phone_source"] = "", ""
        save(conv, req)
        return (
            "That number has already had its trial class, one per person. Say so, and offer to "
            "help them join (start_join); anything else about passes or prices comes only from "
            "the knowledge base."
        )
    return ""


def resume_booking(conv) -> str | dict:
    """Back from verify_caller (a member booking): carry on with what the caller asked."""
    req = booking_request(conv)
    return advance(conv, req, [], search=True)
