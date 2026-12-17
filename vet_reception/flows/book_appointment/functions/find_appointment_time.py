from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, idnv

READBACK_KEY = "new_booking"
# The details the booking question names. The species and reason aren't in it; a change to
# them after the question is said before the question is asked again. A number the caller
# gave is in it (their only chance to catch a misheard digit); the calling number and the
# number on a verified client's record aren't read out.
QUESTION_FIELDS = ("visit", "when", "pet", "name", "contact")


def booking_request(conv) -> dict:
    req = conv.state.booking
    if not isinstance(req, dict):
        req = {
            "asked_type": "",
            "visit_type": "",
            "day": "",
            "time": "",
            "offer": None,
            "declined": [],
            "pet_name": "",
            "species": "",
            "reason": "",
            "name": "",
            "phone": "",
            "phone_source": "",  # given | caller_id | record
            "phone_unclear": 0,
            "vaccine_note": "",
        }
    return dict(req)


def save(conv, req: dict) -> None:
    conv.state.booking = req


def contact_text(req: dict) -> str:
    if not req["phone"]:
        return ""
    if req["phone_source"] == "caller_id":
        return "the number they're calling from"
    if req["phone_source"] == "record":
        return "the number on their record"
    return idnv.spell_phone(req["phone"])


def offer_text(conv, req: dict) -> str:
    offer = req["offer"]
    v = req["visit_type"]
    when = appointments.say_when(conv, offer["date"], offer["time"])
    if not when.startswith(("today", "tomorrow")):
        when = f"on {when}"
    what = (
        f"a {appointments.label(v)} for {req['pet_name']}"
        if req["pet_name"]
        else (f"{appointments.article(v)} {appointments.label(v)}")
    )
    return f"{what} {when}"


def booking_fields(conv, req: dict) -> list[tuple[str, str]]:
    offer = req.get("offer") or {}
    return [
        ("visit", appointments.label(req["visit_type"]) if req["visit_type"] else ""),
        (
            "when",
            appointments.say_when(conv, offer["date"], offer["time"]) if offer else "",
        ),
        ("pet", req["pet_name"]),
        ("species", f"a {req['species']}" if req["species"] else ""),
        ("reason", f"the reason: {req['reason']}" if req["reason"] else ""),
        ("name", req["name"]),
        ("contact", contact_text(req)),
    ]


def book_question(conv, req: dict) -> str:
    """'Shall I book a checkup for Pepper on Thursday the 15th at 9am, under Emma Larson,
    on five zero three, five five five, zero one four two'."""
    offer = req["offer"]
    v = req["visit_type"]
    when = appointments.short_when(conv, offer["date"], offer["time"])
    if not when.startswith(("today", "tomorrow")):
        when = f"on {when}"
    question = (
        f"Shall I book {appointments.article(v)} {appointments.label(v)} for {req['pet_name']} "
        f"{when}, under {req['name']}"
    )
    if req["phone"] and req["phone_source"] == "given":
        question += f", on {idnv.spell_phone(req['phone'])}"
    return question


def confirm_booking(conv, req: dict, lead: str = "") -> str:
    """Record what the caller is about to hear and return the question, led by
    any changed detail the question doesn't name, and any note (lead) for the caller."""
    changed, mode = appointments.readback_changes(
        conv, READBACK_KEY, booking_fields(conv, req)
    )
    extra = (
        [v for k, v in changed.items() if k not in QUESTION_FIELDS]
        if mode == "changes"
        else []
    )
    return appointments.ask_yes_no(
        book_question(conv, req), "; ".join(extra), lead=lead
    )


def missing_pet(req: dict) -> str:
    if not req["pet_name"]:
        return "the pet's name"
    if not req["species"]:
        return f"whether {req['pet_name']} is a dog or a cat"
    return ""


def missing_owner(req: dict) -> str:
    if not req["name"]:
        return "the owner's first and last name"
    if not req["phone"]:
        return "the best phone number to reach them"
    return ""


def next_step(conv, req: dict) -> str:
    if not req["visit_type"]:
        return "Ask what the visit is for."
    pet = missing_pet(req)
    if pet:
        return f"Ask for {pet}, then call update_pet_details with it."
    if not req.get("offer"):
        return "Call find_appointment_time to find a time to offer."
    owner = missing_owner(req)
    if owner:
        return f"Ask for {owner}, then call update_pet_details with it."
    return (
        "Wait for the answer to booking it, or a change. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call book_appointment with caller_confirmed='false' and "
        "ask the question it gives."
    )


def request_state(conv) -> str:
    req = booking_request(conv)
    offer = req.get("offer")
    lines = [
        "Task: book a visit",
        "Visit: "
        + (appointments.label(req["visit_type"]) if req["visit_type"] else "not given"),
        "Asked for: "
        + (" ".join(x for x in (req["day"], req["time"]) if x) or "soonest"),
        "Offered: "
        + (
            appointments.say_when(conv, offer["date"], offer["time"])
            if offer
            else "nothing yet"
        ),
        "Pet: "
        + (
            " ".join(
                x
                for x in (
                    req["pet_name"],
                    f"({req['species']})" if req["species"] else "",
                )
                if x
            )
            or "not given"
        ),
        "Owner: " + (req["name"] or "name not given"),
        "Contact number: " + (contact_text(req) or "not given"),
    ]
    return appointments.call_state(conv, lines, next_step(conv, req))


def _use_record(conv, req: dict) -> None:
    """A verified client: the owner's name and number come from their record, and a pet
    on the record brings its species."""
    client = idnv.customer(conv)
    if not client:
        return
    if not req["name"]:
        req["name"] = f"{client['first_name']} {client['last_name']}".strip()
    if not req["phone"]:
        req["phone"], req["phone_source"] = client["phone"], "record"
    pets = client.get("pets") or []
    if not req["pet_name"] and len(pets) == 1 and req["asked_type"] == "vaccine_visit":
        req["pet_name"] = pets[0]["name"]
    pet = api_client.find_pet(client, req["pet_name"])
    if pet and not req["species"]:
        req["species"] = pet["species"]


def resolve_visit(conv, req: dict) -> tuple[str, str]:
    """The visit to book and a note for the caller, or ('', gate) when the caller has to be
    verified first. A vaccine-only visit needs the pet's record: a checkup here in the last
    12 months. Otherwise the vaccine is given at a checkup."""
    asked = req["asked_type"]
    if asked != "vaccine_visit":
        return asked, ""
    months = appointments.VACCINE_EXAM_MONTHS
    rule = (
        f"Tell the caller, in one sentence, that a vaccine-only visit is for pets that had a "
        f"checkup here in the last {months} months"
    )
    if idnv.has_failed(conv):
        return (
            "wellness_exam",
            f"{rule}, so the vaccine is given at a checkup. Offer that.",
        )
    if not idnv.is_verified(conv):
        gate = idnv.require(conv, "book_appointment")
        return "", (
            "A vaccine-only visit needs the pet's last checkup from their record. Say you'll "
            f"just find their record first. {gate}"
        )
    client = idnv.customer(conv)
    pets = client.get("pets") or []
    pet = api_client.find_pet(client, req["pet_name"])
    if not pet and not req["pet_name"] and len(pets) > 1:
        return (
            "",
            "Ask which pet the vaccine is for, then call update_pet_details with the name.",
        )
    if pet and pet.get("last_exam_months", 99) <= months:
        return "vaccine_visit", ""
    name = req["pet_name"] or "this pet"
    why = (
        f"{name}'s last checkup here was more than {months} months ago"
        if pet
        else f"we don't have a checkup for {name} here in that time"
    )
    return (
        "wellness_exam",
        f"{rule}, and {why}, so the vaccine is given at a checkup. Offer that.",
    )


def advance(conv, req: dict, notes: list[str], search: bool) -> str | dict:
    """Shared by find_appointment_time, update_pet_details and the return from verify_caller:
    work out the visit, ask for what's missing, find a slot, or give the question."""
    _use_record(conv, req)
    if not req["asked_type"]:
        save(conv, req)
        return (
            "Ask what the visit is for (a checkup, vaccines, or a sick visit for a pet that's "
            "unwell), then call find_appointment_time with it."
            f"\n\n{request_state(conv)}"
        )
    before_type = req["visit_type"]
    visit, note = resolve_visit(conv, req)
    if not visit:
        save(conv, req)
        return (
            f"{note}\n\n{request_state(conv)}" if "verify_caller" not in note else note
        )
    if visit != before_type:
        search = True
        if note and req["vaccine_note"] != note:
            req["vaccine_note"] = note
            notes.insert(0, note)
    req["visit_type"] = visit

    pet = missing_pet(req)
    if pet:
        save(conv, req)
        lead = " ".join(notes)
        return (
            f"{lead} Ask for {pet}, then call update_pet_details with it.".strip()
            + f"\n\n{request_state(conv)}"
        )

    if search or not req["offer"]:
        slot, slot_note = appointments.slot_for(
            conv, req["visit_type"], req, declined=req["declined"]
        )
        if slot_note:
            notes.append(slot_note)
        if not slot:
            req["offer"] = None
            save(conv, req)
            return " ".join(notes) + f"\n\n{request_state(conv)}"
        req["offer"] = slot
        conv.write_metric("TIME_OFFERED")
    save(conv, req)
    return offer_or_question(conv, req, " ".join(notes))


def offer_or_question(conv, req: dict, note: str = "") -> str:
    """Once a time is offered: ask for the detail still missing, or give the question
    to book it."""
    calling = conv.state.caller_phone or ""
    if req["name"] and not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_source"] = calling, "caller_id"
        save(conv, req)
    missing = missing_pet(req) or missing_owner(req)
    if missing:
        ask = f"ask for {missing}, and call update_pet_details with it."
        if req.get("offer_said") == req["offer"] and not note:
            return f"Now {ask}\n\n{request_state(conv)}"
        req["offer_said"] = req["offer"]
        save(conv, req)
        return (
            f"{note} Tell the caller {offer_text(conv, req)} is available, in one short sentence. "
            f"Then {ask}\n\n{request_state(conv)}"
        ).strip()
    confirm = confirm_booking(conv, req, lead=note)
    on_yes = (
        "On a yes or an 'okay', call book_appointment with caller_confirmed='true'."
    )
    return f"{confirm} {on_yes}\n\n{request_state(conv)}"


@func_description(
    "Find a time for the visit the caller wants: the visit type, opening hours, free slots, how far ahead, and whether a vaccine-only visit is allowed are checked here, and it offers one time. Call it whenever they say what the visit is for or a day or time, or turn down the time you offered. The pet's and owner's details go to update_pet_details."
)
@func_parameter(
    "visit_type",
    "What the visit is for: 'wellness_exam' (a checkup, with any vaccines due), 'vaccine_visit' (vaccines only), or 'sick_visit' (a pet that's unwell or hurt, not an emergency). Empty if not said.",
)
@func_parameter(
    "date",
    "The day they want as YYYY-MM-DD (use the date guide); for a span like 'next week', its first day. If nothing is free that day, the nearest later time is offered. Empty for the soonest, or if they haven't changed it.",
)
@func_parameter(
    "time",
    "The time they want: morning, afternoon, evening or any; or a specific time as HH:MM 24-hour (2pm is 14:00). Empty if they haven't said.",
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
    visit_type: str,
    date: str,
    time: str,
    wants_different_time: str,
):
    if conv.state.booked_appointment_id:
        return (
            "This visit is already booked. For another visit, call start_booking; to move it, "
            "call start_reschedule."
        )

    req = booking_request(conv)
    before = (req["asked_type"], req["day"], req["time"])
    asked_type = appointments.parse_visit_type(visit_type)
    if asked_type is None:
        return appointments.must_be("visit_type", appointments.VISIT_TYPES)
    problem = appointments.take_when(conv, req, date, time)
    if problem:
        return problem
    if asked_type:
        req["asked_type"] = asked_type

    rejected = appointments.is_true(wants_different_time) and bool(req["offer"])
    if rejected:
        offer = req["offer"]
        req["declined"] = req["declined"] + [f"{offer['date']} {offer['time']}"]
        conv.write_metric("OFFERED_TIME_REJECTED")
        if len(req["declined"]) >= appointments.MAX_REJECTED_OFFERS:
            req["offer"] = None
            save(conv, req)
            conv.exit_flow()
            return (
                "Say you're sorry none of the times suited, and offer to take a "
                "message for the clinic team (call start_message if they want one)."
            )

    changed = before != (req["asked_type"], req["day"], req["time"])
    return advance(conv, req, [], search=changed or rejected)


def resume_booking(conv) -> str | dict:
    """Back from verify_caller (a vaccine-only request): carry on with what the caller asked."""
    req = booking_request(conv)
    return advance(conv, req, [], search=False)
