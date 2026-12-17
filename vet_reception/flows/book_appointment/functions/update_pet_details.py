from _gen import *  # <AUTO GENERATED>
from flows.book_appointment.functions.find_appointment_time import (
    advance,
    booking_request,
    request_state,
    save,
)
from functions import appointments, idnv
from functions.handoff import handoff

MAX_UNCLEAR = 3  # unusable phone numbers before the caller is put through


def _clean_name(value) -> str:
    name = " ".join(str(value or "").split())
    if name.lower() in ("", "na", "none", "unknown", "n/a"):
        return ""
    return " ".join(w.capitalize() if w.islower() else w for w in name.split())


def _not_captured(conv, req: dict) -> str | dict:
    req["phone_unclear"] += 1
    save(conv, req)
    if req["phone_unclear"] >= MAX_UNCLEAR:
        return handoff(
            conv,
            "BOOKING_DETAILS_NOT_CAPTURED",
            "Sorry, I'm having trouble getting that down. Let me put you through to the front "
            "desk to finish the booking. One moment please.",
        )
    return (
        f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR}): ask for the "
        "full number, including the area code. Then call update_pet_details again with "
        f"whatever they say, even if it's the same as before.\n\n{request_state(conv)}"
    )


@func_description(
    "Save who the visit is for: the pet's name, whether it's a dog or a cat, the reason for a sick visit, the owner's name and the best phone number. Call it whenever the caller gives or corrects any of these. Once a time is offered and the details are known, it gives you the question to book it."
)
@func_parameter("pet_name", "The pet's name, e.g. 'Pepper'. Empty if not given.")
@func_parameter(
    "species",
    "'dog' (any breed or puppy, e.g. a golden retriever), 'cat' (any breed or kitten), or 'other' for any other animal (a rabbit, a bird). Empty if not given.",
)
@func_parameter(
    "reason",
    "Why the pet needs a sick visit, briefly, in the caller's words. Empty if not given.",
)
@func_parameter(
    "owner_name",
    "The owner's first and last name, e.g. 'Emma Larson'. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The best contact number the caller gave, as digits, e.g. '5035550142'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
def update_pet_details(
    conv: Conversation,
    flow: Flow,
    pet_name: str,
    species: str,
    reason: str,
    owner_name: str,
    phone_number: str,
):
    if conv.state.booked_appointment_id:
        return (
            "This visit is already booked. For another visit, call start_booking; to move it, "
            "call start_reschedule."
        )
    req = booking_request(conv)
    before = (req["pet_name"], req["species"])
    pet = _clean_name(pet_name)
    if pet:
        req["pet_name"] = pet
    kind = appointments.parse_species(species)
    if kind is None:
        return appointments.must_be("species", (*appointments.SPECIES, "other"))
    if kind == "other":
        save(conv, req)
        seen = " and ".join(f"{s}s" for s in appointments.SPECIES)
        return (
            f"This call can only book visits for {seen}, so this visit can't be booked here. Tell "
            "the caller kindly, without saying whether we see other animals (that comes only "
            "from the knowledge base) or recommending another clinic, then ask if there's "
            "anything else."
        )
    if kind:
        req["species"] = kind
    text = " ".join(str(reason or "").split())
    if text and text.lower() not in ("na", "none", "n/a"):
        req["reason"] = text
    name = _clean_name(owner_name)
    if name:
        req["name"] = name
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_source"] = digits, "given"
        else:
            return _not_captured(conv, req)
    save(conv, req)
    search = before[0] != req["pet_name"] and req["asked_type"] == "vaccine_visit"
    return advance(conv, req, [], search=search)
