import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from functions import dates, idnv
from functions.start_tow_in import begin_tow_in

READBACK_KEY = "new_booking"
# The details the booking question names. The vehicle and the concern aren't in it; a change
# to them after the question is said before the question is asked again. A number the caller
# gave is in it (their only chance to catch a misheard digit); the calling number isn't read
# out.
QUESTION_FIELDS = ("service", "how", "when", "name", "contact")


def booking_request(conv) -> dict:
    req = conv.state.booking
    if not isinstance(req, dict):
        req = {
            "service": "",
            "arrival": "",
            "date": "",  # YYYY-MM-DD, checked; '' for the soonest
            "part": "",  # morning | afternoon | evening | any
            "at": "",  # HH:MM, checked
            "offer": None,
            "offer_said": None,
            "declined": [],
            "vehicle": "",
            "concern": "",
            "name": "",
            "phone": "",
            "phone_source": "",  # given | caller_id
            "phone_unclear": 0,
            "ride": "",  # none | loaner; '' until asked (drop-offs of loaner jobs only)
        }
    return dict(req)


def save(conv, req: dict) -> None:
    conv.state.booking = req


def contact_text(req: dict) -> str:
    if not req["phone"]:
        return ""
    if req["phone_source"] == "caller_id":
        return "the number they're calling from"
    return idnv.spell_phone(req["phone"])


def how_text(req: dict) -> str:
    """'while you wait', 'drop-off', 'drop-off with a loaner'."""
    if req["arrival"] == "wait":
        return "while you wait"
    if req["arrival"] != "drop_off":
        return ""
    return "drop-off with a loaner" if req["ride"] == "loaner" else "drop-off"


def booking_fields(conv, req: dict) -> list[tuple[str, str]]:
    offer = req.get("offer") or {}
    return [
        ("service", shop.label(req["service"]) if req["service"] else ""),
        ("how", how_text(req)),
        ("when", shop.say_when(conv, offer["date"], offer["time"]) if offer else ""),
        ("vehicle", f"the vehicle: {req['vehicle']}" if req["vehicle"] else ""),
        ("concern", f"the concern: {req['concern']}" if req["concern"] else ""),
        ("name", req["name"]),
        ("contact", contact_text(req)),
    ]


def book_question(conv, req: dict) -> str:
    """'Shall I book an oil change while you wait tomorrow at 9am, under Karen Whitley, on
    three zero three, five five five, zero one six two'."""
    offer = req["offer"]
    s = req["service"]
    when = shop.short_when(conv, offer["date"], offer["time"])
    question = (
        f"Shall I book {shop.article(s)} {shop.label(s)} {how_text(req)} {when}, "
        f"under {req['name']}"
    )
    if req["phone"] and req["phone_source"] == "given":
        question += f", on {idnv.spell_phone(req['phone'])}"
    return question


def confirm_booking(conv, req: dict, lead: str = "") -> str:
    """Record what the caller is about to hear and return the question, led by
    any changed detail the question doesn't name, and any note (lead) for the caller."""
    changed, mode = shop.readback_changes(conv, READBACK_KEY, booking_fields(conv, req))
    extra = (
        [v for k, v in changed.items() if k not in QUESTION_FIELDS]
        if mode == "changes"
        else []
    )
    return shop.ask_yes_no(book_question(conv, req), "; ".join(extra), lead=lead)


def missing_job(req: dict) -> str:
    if not req["service"]:
        return "what the car needs (the service, or the problem it has)"
    if not req["arrival"]:
        return "whether they'll wait for it or drop the car off"
    return ""


def missing_details(req: dict) -> str:
    if not req["vehicle"]:
        return "the car's year, make and model"
    if not req["name"]:
        return "their first and last name"
    if not req["phone"]:
        return "the best phone number to reach them"
    if (
        req["arrival"] == "drop_off"
        and shop.loaner_ok(req["service"])
        and not req["ride"]
    ):
        return (
            "whether they'd like a loaner while the car is in; pass their answer as ride, "
            "'loaner', or 'none' if they don't"
        )
    return ""


def next_step(conv, req: dict) -> str:
    job = missing_job(req)
    if job:
        return f"Ask {job}, then call find_service_time with it."
    if not req.get("offer"):
        return "Call find_service_time to find a time to offer."
    details = missing_details(req)
    if details:
        return f"Ask for {details}, then call update_booking_details with it."
    return (
        "Wait for the answer to booking it, or a change. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call book_service with caller_confirmed='false' and ask "
        "the question it gives."
    )


def rides_line(req: dict) -> str:
    """What this job allows, so the agent never promises a loaner or waiting it can't have."""
    s = req["service"]
    if not s:
        return ""
    wait = (
        "can be waited for" if shop.can_wait(s) else "is a drop-off only (over an hour)"
    )
    loaner = (
        "a loaner is possible on a drop-off"
        if shop.loaner_ok(s)
        else "no loaner (loaners are only for all-day jobs like a diagnostic or maintenance)"
    )
    return f"This job: {wait}; {loaner}"


def asked_text(conv, req: dict) -> str:
    """What the caller asked for, as checked: 'Friday the 23rd, morning' or 'soonest'."""
    when = []
    if req["date"]:
        when.append(f"from {shop.short_date(conv, req['date'])}")
    if req["at"]:
        when.append(f"at {req['at']}")
    elif req["part"] and req["part"] != "any":
        when.append(req["part"])
    return ", ".join(when) or "soonest"


def find_slot(conv, req: dict) -> tuple[dict | None, str]:
    day = dates.iso(req["date"])
    return shop.find_slot(
        conv, day, day, req["part"], req["at"], declined=req["declined"]
    )


def request_state(conv) -> str:
    req = booking_request(conv)
    offer = req.get("offer")
    lines = [
        "Task: book a service",
        "Service: " + (shop.label(req["service"]) if req["service"] else "not given"),
        "Wait or drop off: " + (how_text(req) or "not given"),
        "Asked for: " + asked_text(conv, req),
        "Offered: "
        + (
            shop.say_when(conv, offer["date"], offer["time"])
            if offer
            else "nothing yet"
        ),
        rides_line(req),
        "Vehicle: " + (req["vehicle"] or "not given"),
        "Name: " + (req["name"] or "not given"),
        "Contact number: " + (contact_text(req) or "not given"),
    ]
    return shop.call_state(conv, lines, next_step(conv, req))


def check_rules(conv, req: dict, notes: list[str]) -> None:
    """Waiting only for short jobs, loaners only for all-day jobs."""
    s = req["service"]
    if s and req["arrival"] == "wait" and not shop.can_wait(s):
        req["arrival"] = "drop_off"
        notes.append(
            f"Waiting is only for jobs under an hour, so {shop.article(s)} {shop.label(s)} "
            "is a drop-off. Say so in one sentence."
        )
    if req["arrival"] == "wait":
        req["ride"] = ""
    if req["ride"] == "loaner" and s and not shop.loaner_ok(s):
        req["ride"] = ""
        instead = " Offer waiting for it once." if shop.can_wait(s) else ""
        notes.append(
            "Loaner cars are only for drop-offs we keep all day, like a diagnostic or a "
            f"maintenance service. Tell the caller that.{instead} Never offer any other ride."
        )


def advance(conv, req: dict, notes: list[str], search: bool) -> str | dict:
    """Shared by find_service_time and update_booking_details: ask for what's missing, find
    a slot, or give the question."""
    check_rules(conv, req, notes)
    job = missing_job(req)
    if job:
        save(conv, req)
        lead = " ".join(notes)
        return (
            f"{lead} Ask {job}, then call find_service_time with it.".strip()
            + f"\n\n{request_state(conv)}"
        )
    if search or not req["offer"]:
        slot, slot_note = find_slot(conv, req)
        if slot_note:
            notes.append(slot_note)
        if not slot:
            req["offer"] = None
            save(conv, req)
            return " ".join(notes) + f"\n\n{request_state(conv)}"
        req["offer"] = slot
        conv.write_metric("TIME_OFFERED")
        check_rules(conv, req, notes)
    save(conv, req)
    return offer_or_question(conv, req, " ".join(notes))


def offer_text(conv, req: dict) -> str:
    offer = req["offer"]
    when = shop.short_when(conv, offer["date"], offer["time"])
    return f"{shop.article(req['service'])} {shop.label(req['service'])} {when}"


def offer_or_question(conv, req: dict, note: str = "") -> str | dict:
    """Once a time is offered: ask for the detail still missing, or give the question to book it."""
    calling = conv.state.caller_phone or ""
    if req["name"] and not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_source"] = calling, "caller_id"
        save(conv, req)
    missing = missing_details(req)
    if missing:
        ask = f"ask for {missing}, and call update_booking_details with it."
        if req.get("offer_said") == req["offer"]:
            return f"{note} Now {ask}".strip() + f"\n\n{request_state(conv)}"
        req["offer_said"] = req["offer"]
        save(conv, req)
        return (
            f"{note} Tell the caller {offer_text(conv, req)} is available, in one short sentence. "
            f"Then {ask}\n\n{request_state(conv)}"
        ).strip()
    confirm = confirm_booking(conv, req, lead=note)
    on_yes = "On a yes or an 'okay', call book_service with caller_confirmed='true'."
    if confirm.startswith("Ask just this"):
        # Nothing else to say first: the question goes back to be asked word for word, so it
        # isn't reworded into one that isn't a question (seen on RSN-1, once ending in a 422).
        return (
            f'NOT BOOKED YET. Ask just this, word for word: "{book_question(conv, req)}?" Then '
            f"wait for the answer. {on_yes}\n\n{request_state(conv)}"
        )
    return f"{confirm} {on_yes}\n\n{request_state(conv)}"


@func_description(
    "Find a time for the service the caller wants: whether it can be waited for, the opening hours, free slots, notice and how far ahead are checked here, and it offers one time. Call it whenever they say what the car needs, wait or drop-off, a day or time, or turn down the time you offered. The car and the caller's details go to update_booking_details."
)
@func_parameter(
    "service",
    "What the car needs, exactly one of: oil_change, tire_rotation, brake_inspection, battery_test, recall_check, alignment, diagnostic (warning lights, noises, leaks, AC), maintenance. Empty if not said.",
)
@func_parameter(
    "arrival", "'wait' or 'drop_off', as the caller chose. Empty if not said."
)
@func_parameter(
    "date",
    "The day they want as YYYY-MM-DD (use the date guide); for a span like 'next week', its first day. If nothing is free that day, the nearest later time is offered. Empty for the soonest, or if they haven't changed it.",
)
@func_parameter(
    "time",
    "The time they want: morning ('first thing' or 'early' too), afternoon, evening or any; or a specific time as HH:MM 24-hour (2pm is 14:00). Empty if they haven't said.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the time you offered without saying what they want instead. Otherwise 'false'.",
)
@func_parameter(
    "warning_sign",
    "A do-not-drive sign the caller described, exactly one of: brakes_failing (brakes failing or the pedal sinking), smoke_or_burning, flashing_check_engine (a FLASHING check-engine light), overheating (or steam), fuel_leak (or a strong fuel smell), steering_failure, oil_pressure_light. 'none' or empty if none; a steady check-engine light is not one.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check what we have.", 3), ("One more moment.", 3)],
)
def find_service_time(
    conv: Conversation,
    flow: Flow,
    service: str,
    arrival: str,
    date: str,
    time: str,
    wants_different_time: str,
    warning_sign: str,
):
    sign = shop.parse_warning_sign(warning_sign)
    if sign is None:
        return shop.must_be("warning_sign", (*shop.WARNING_SIGNS, "none"))
    if sign or conv.state.do_not_drive_sign:
        return begin_tow_in(conv, sign or conv.state.do_not_drive_sign, "")
    if conv.state.booked_id:
        return "This service is already booked. For another one, call start_booking."

    req = booking_request(conv)
    wanted = shop.parse_service(service)
    if wanted is None:
        return shop.must_be("service", shop.SERVICES)
    how = shop.parse_arrival(arrival)
    if how is None:
        return shop.must_be("arrival", shop.ARRIVALS)
    part, at = "", None
    if str(time or "").strip():
        part, at = dates.time_of_day(time) or "", dates.hhmm(time)
        if not part and not at:
            return (
                f"time must be one of: {', '.join(dates.TIMES_OF_DAY)}, or HH:MM in 24-hour form "
                "(2:30pm is 14:30). If the caller didn't say am or pm and it isn't clear, ask "
                "them, then call again."
            )
    day = None
    if str(date or "").strip():
        day, error = dates.check_day(conv, date)
        if error:
            return error

    before = (req["service"], req["date"], req["part"], req["at"])
    if wanted:
        req["service"] = wanted
    if how:
        req["arrival"] = how
    if day:
        req["date"] = day.isoformat()
    if part:
        req["part"] = part
        req["at"] = ""
    if at:
        req["at"] = at.strftime("%H:%M")

    rejected = shop.is_true(wants_different_time) and bool(req["offer"])
    if rejected:
        offer = req["offer"]
        req["declined"] = req["declined"] + [f"{offer['date']} {offer['time']}"]
        conv.write_metric("OFFERED_TIME_REJECTED")
        if len(req["declined"]) >= shop.MAX_REJECTED_OFFERS:
            req["offer"] = None
            save(conv, req)
            conv.exit_flow()
            return (
                "Say you're sorry none of the times suited, and offer to take a message for the "
                "service team (call start_message if they want one)."
            )

    changed = before[1:] != (req["date"], req["part"], req["at"])
    return advance(
        conv, req, [], search=changed or rejected or before[0] != req["service"]
    )
