from _gen import *  # <AUTO GENERATED>
from functions import bookings, idnv

READBACK_KEY = "new_booking"


def booking_request(conv) -> dict:
    req = conv.state.booking
    if not isinstance(req, dict):
        req = {
            "service": "",
            "stylist": "",
            "stylist_asked": False,
            "history": "",
            "day": "",  # YYYY-MM-DD, '' for any day
            "time": [],  # what bookings.when_wanted returned; [] for any time
            "offer": None,
            "offer_said": None,
            "declined": [],
            "name": "",
            "phone": "",
            "phone_from_caller_id": False,
            "phone_unclear": 0,
        }
    return dict(req)


def save(conv, req: dict) -> None:
    conv.state.booking = req


def first_color(req: dict) -> bool:
    return bookings.is_color(req["service"]) and req["history"] == "new"


def contact_text(req: dict) -> str:
    if not req["phone"]:
        return ""
    if req["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(req["phone"])


def offer_text(conv, req: dict) -> str:
    """ "a men's cut with Theo tomorrow, Saturday, October 31st at 10am"."""
    offer = req["offer"]
    when = bookings.say_when(conv, offer["date"], offer["time"])
    if not when.startswith(("today", "tomorrow")):
        when = f"on {when}"
    stylist = bookings.stylist_name(offer["stylist"])
    return f"{bookings.a_label(req['service'])} with {stylist} {when}"


def booking_fields(conv, req: dict) -> list[tuple[str, str]]:
    offer = req.get("offer") or {}
    return [
        ("service", bookings.label(req["service"]) if req["service"] else ""),
        ("stylist", offer.get("stylist", "")),
        (
            "when",
            bookings.say_when(conv, offer["date"], offer["time"]) if offer else "",
        ),
        ("name", req["name"]),
        ("contact", contact_text(req)),
    ]


def book_question(conv, req: dict) -> str:
    """'Shall I book a men's cut with Theo on Tuesday the 3rd at 10am, on five zero three, five
    five five, zero one four two'. The name isn't read back: the question names the action,
    the item and the number the caller gave, nothing more."""
    offer = req["offer"]
    question = (
        f"Shall I book {bookings.a_label(req['service'])} with "
        f"{bookings.stylist_name(offer['stylist'])} "
        f"{bookings.short_when(conv, offer['date'], offer['time'])}"
    )
    if req["phone"] and not req["phone_from_caller_id"]:
        question += f", on {idnv.spell_phone(req['phone'])}"
    return question


def confirm_booking(conv, req: dict) -> str:
    """Record what the caller is about to hear and return the question. Every
    detail is in the question, so a correction is heard in the question asked again."""
    bookings.readback_changes(conv, READBACK_KEY, booking_fields(conv, req))
    return bookings.ask_yes_no(book_question(conv, req))


def missing_detail(req: dict) -> str:
    if not req["name"]:
        return "their first and last name"
    if not req["phone"]:
        return "the best phone number to reach them"
    return ""


def next_step(conv, req: dict) -> str:
    if not req["service"]:
        return "Ask which service they'd like."
    if bookings.is_color(req["service"]) and not req["history"]:
        return "Ask whether they've had color with us before."
    if not req.get("offer"):
        return "Call find_appointment_time to find a time to offer."
    missing = missing_detail(req)
    if missing:
        return f"Ask for {missing}, then call update_client_details with it."
    return (
        "Wait for the answer to booking it, or a change. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call book_appointment with caller_confirmed='false' and "
        "ask the question it gives."
    )


def request_state(conv) -> str:
    req = booking_request(conv)
    offer = req.get("offer")
    stylist = {"": "not asked yet", "any": "anyone"}.get(
        req["stylist"], bookings.stylist_name(req["stylist"])
    )
    lines = [
        "Task: book a service",
        "Service: "
        + (bookings.label(req["service"]) if req["service"] else "not given"),
        "Stylist: " + stylist,
    ]
    if bookings.is_color(req["service"]):
        lines.append(
            "Had color with us before: "
            + {"new": "no (first color)", "returning": "yes"}.get(
                req["history"], "not asked yet"
            )
        )
    lines += [
        "Asked for: "
        + (bookings.say_wanted(conv, req["day"], req["time"]) or "soonest"),
        "Offered: " + (offer_text(conv, req) if offer else "nothing yet"),
        "Name: " + (req["name"] or "not given"),
        "Contact number: " + (contact_text(req) or "not given"),
    ]
    return bookings.call_state(conv, lines, next_step(conv, req))


def offer_or_question(conv, req: dict, note: str = "") -> str:
    """Once a time is offered: ask for the detail still missing, or give the question to book it. Shared by find_appointment_time and update_client_details."""
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if req["name"] and not req["phone"] and calling:
        req["phone"], req["phone_from_caller_id"] = calling, True
        save(conv, req)
    missing = missing_detail(req)
    if missing:
        ask = f"ask for {missing}, and call update_client_details with it."
        if req.get("offer_said") == req["offer"] and not note:
            return f"Now {ask}\n\n{request_state(conv)}"
        req["offer_said"] = req["offer"]
        save(conv, req)
        return (
            f"{note} Tell the caller {offer_text(conv, req)} is available, in one short sentence. "
            f"Then {ask}\n\n{request_state(conv)}"
        ).strip()
    confirm = confirm_booking(conv, req)
    on_yes = (
        "On a yes or an 'okay', call book_appointment with caller_confirmed='true'."
    )
    return f"{note} {confirm} {on_yes}".strip() + f"\n\n{request_state(conv)}"


def _ask(conv, req: dict, say: str) -> str:
    save(conv, req)
    return f"{say} Then call find_appointment_time with the answer.\n\n{request_state(conv)}"


@func_description(
    "Find a time for the service the caller wants: the service, the stylist, color history, opening hours, free times, notice and the patch test are checked here, and it offers one time. Call it whenever they say the service, a stylist, whether they've had color with us before, or a day or time, or turn down the time you offered. Their name and number go to update_client_details."
)
@func_parameter(
    "service",
    "The service id: womens_cut, mens_cut, child_cut (under 12), blowout, single_color (all-over color or root touch-up), highlights, balayage, brows, color_consultation; 'cut' for a haircut when they haven't said whose; 'not_offered' for anything else (nails, lashes, makeup, extensions, keratin, perms, spray tans, massage, facials). Empty if not said.",
)
@func_parameter(
    "stylist",
    "The stylist they want, lowercase: 'nadia', 'theo', 'imani' or 'rosa'; 'any' only if the caller said anyone is fine; 'other' for a name we don't have. Empty if they haven't said: the tool asks.",
)
@func_parameter(
    "color_history",
    "For a color: exactly 'new' if they've never had color with us, 'returning' if they have. Empty if not said.",
)
@func_parameter(
    "preferred_day",
    "The day they want as YYYY-MM-DD, worked out from the date guide ('next week': its Monday). If what they said could be more than one day, ask first. 'any' for no particular day or the soonest. Empty if not said.",
)
@func_parameter(
    "preferred_time",
    "The time they want: 'morning', 'afternoon', 'evening', a start time as 24-hour HH:MM (2pm is 14:00), 'after HH:MM' for that time or later ('from noon onward' = 'after 12:00'), or 'any'. Empty if not said.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the time you offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check what we have.", 3), ("One more moment.", 3)],
)
def find_appointment_time(
    conv: Conversation,
    flow: Flow,
    service: str,
    stylist: str,
    color_history: str,
    preferred_day: str,
    preferred_time: str,
    wants_different_time: str,
):
    if conv.state.booked_booking_id:
        return (
            "This booking is already made. For another service, call start_booking; to move it, "
            "call start_move."
        )

    req = booking_request(conv)
    before = (req["service"], req["stylist"], req["history"], req["day"], req["time"])
    asked = bookings.parse_service(service)
    if not bookings.blank(service) and not asked:
        return (
            "service must be one of: " + ", ".join(bookings.SERVICE_CHOICES) + ". Call "
            f"find_appointment_time again with the one that fits.\n\n{request_state(conv)}"
        )
    history = bookings.parse_history(color_history)
    if not bookings.blank(color_history) and not history:
        return (
            "color_history must be 'new' or 'returning'. Ask whether they've had color with us "
            f"before, then call find_appointment_time again.\n\n{request_state(conv)}"
        )
    day, wanted_time, error = bookings.when_wanted(conv, preferred_day, preferred_time)
    if error:
        return f"{error}\n\n{request_state(conv)}"
    if day is not None:
        req["day"] = day
    if wanted_time is not None:
        req["time"] = wanted_time
    if asked == "not_offered":
        save(conv, req)
        return (
            "That isn't a service this call can book. Say so in one sentence, without saying "
            "whether we offer it (that comes only from the knowledge base), tell them what you "
            "can book if they ask, and ask which service they'd like."
            f"\n\n{request_state(conv)}"
        )
    if asked == "cut":
        return _ask(
            conv,
            req,
            "Ask whether it's a women's cut and style, a men's cut, or a child's cut for under 12.",
        )
    if asked:
        req["service"] = asked
    if history:
        req["history"] = history

    if not req["service"]:
        return _ask(conv, req, "Ask which service they'd like.")
    svc = req["service"]

    wanted = bookings.parse_stylist(stylist)
    if wanted == "unknown":
        return _ask(
            conv,
            req,
            f"We don't have a stylist by that name (stylist must be 'nadia', 'theo', 'imani', "
            f"'rosa' or 'any'). Ask whether they'd like {bookings.who_does(svc)} or anyone.",
        )
    if wanted and wanted != "any" and wanted not in bookings.SERVICES[svc]["who"]:
        req["stylist"] = ""
        req["stylist_asked"] = True
        return _ask(
            conv,
            req,
            f"{bookings.stylist_name(wanted)} doesn't do {bookings.label(svc)}. Say so, and offer "
            f"{bookings.who_does(svc)} instead, or anyone.",
        )
    if wanted:
        req["stylist"] = wanted
    if (
        req["stylist"] not in ("", "any")
        and req["stylist"] not in bookings.SERVICES[svc]["who"]
    ):
        req["stylist"] = ""  # a stylist chosen for another service

    if bookings.is_color(svc) and not req["history"]:
        return _ask(conv, req, "Ask whether they've had color with us before.")
    if not req["stylist"]:
        if len(bookings.SERVICES[svc]["who"]) == 1 or req["stylist_asked"]:
            req["stylist"] = "any"
        else:
            req["stylist_asked"] = True
            return _ask(
                conv,
                req,
                'Ask once: "Do you have a stylist in mind, or is anyone fine?"',
            )

    rejected = bookings.is_true(wants_different_time) and bool(req["offer"])
    if rejected:
        offer = req["offer"]
        req["declined"] = req["declined"] + [
            f"{offer['date']} {offer['time']} {offer['stylist']}"
        ]
        conv.write_metric("OFFERED_TIME_REJECTED")
        if len(req["declined"]) >= bookings.MAX_REJECTED_OFFERS:
            req["offer"] = None
            save(conv, req)
            conv.exit_flow()
            return (
                "Say you're sorry none of the times suited, and offer to take a message for the "
                "manager (call start_message if they want one)."
            )

    notes = []
    changed = before != (
        req["service"],
        req["stylist"],
        req["history"],
        req["day"],
        req["time"],
    )
    if changed and not rejected:
        req["declined"] = []
    if changed or rejected or not req["offer"]:
        slot, note = bookings.find_slot(
            conv,
            svc,
            req["stylist"],
            req["day"],
            req["time"],
            first_color=first_color(req),
            declined=req["declined"],
        )
        if note:
            notes.append(note)
        if not slot:
            req["offer"] = None
            save(conv, req)
            return " ".join(notes) + f"\n\n{request_state(conv)}"
        req["offer"] = slot
        conv.write_metric("TIME_OFFERED")
    save(conv, req)
    return offer_or_question(conv, req, " ".join(notes))
