from datetime import date

from _gen import *  # <AUTO GENERATED>
from flows.book_appointment.functions.find_appointment_time import (
    READBACK_KEY,
    book_question,
    booking_fields,
    booking_request,
    confirm_booking,
    missing_owner,
    missing_pet,
    offer_or_question,
    request_state,
    save,
)
from functions import api_client, appointments, idnv
from functions.handoff import handoff

ON_YES = (
    "On a yes or an 'okay', call book_appointment again with caller_confirmed='true'."
)


@func_description(
    "Book the visit, once the caller has said yes to the question. Books exactly what the caller heard; if anything changed since, it asks again first."
)
@func_parameter(
    "slot_date", "The date of the time you offered, YYYY-MM-DD. Empty if none."
)
@func_parameter("slot_time", "The time you offered, 24-hour HH:MM. Empty if none.")
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, booking that in for you now.", 3), ("Just a moment.", 3)],
)
def book_appointment(
    conv: Conversation,
    flow: Flow,
    slot_date: str,
    slot_time: str,
    caller_confirmed: str,
):
    if conv.state.booked_appointment_id:
        return (
            "This visit is already booked; don't book it again. For another visit, call "
            "start_booking. Otherwise ask if there's anything else."
        )
    req = booking_request(conv)
    offer = req.get("offer")
    if not offer:
        return (
            "No time has been offered yet. Call find_appointment_time first."
            f"\n\n{request_state(conv)}"
        )
    mismatch = appointments.offered_mismatch(slot_date, slot_time, offer)
    if mismatch:
        return mismatch
    if mismatch == "":
        when = appointments.say_when(conv, offer["date"], offer["time"])
        return (
            f"The time you offered is {when}; only that time can be booked. If the caller wants a "
            f"different one, call find_appointment_time with it.\n\n{request_state(conv)}"
        )
    if missing_pet(req) or missing_owner(req):
        return offer_or_question(conv, req)

    if not appointments.readback_is_current(
        conv, READBACK_KEY, booking_fields(conv, req)
    ):
        return f"NOT BOOKED YET. {confirm_booking(conv, req)} {ON_YES}\n\n{request_state(conv)}"
    question = book_question(conv, req)
    if not appointments.is_true(caller_confirmed):
        return appointments.ask_again(question, ON_YES)

    # Re-check the slot is still free before writing anything.
    day = date.fromisoformat(offer["date"])
    if offer["time"] not in appointments.open_slots(conv, req["visit_type"], day):
        slot, note = appointments.slot_for(
            conv, req["visit_type"], req, declined=req["declined"]
        )
        req["offer"] = slot
        save(conv, req)
        if not slot:
            return f"That time has just gone. {note}\n\n{request_state(conv)}"
        return offer_or_question(conv, req, "That time has just gone.")

    first, _, last = req["name"].partition(" ")
    try:
        booked = api_client.create_appointment(
            conv,
            {"first_name": first, "last_name": last, "phone": req["phone"]},
            {
                "name": req["pet_name"],
                "species": req["species"],
                "reason": req["reason"],
            },
            req["visit_type"],
            offer["date"],
            offer["time"],
        )
    except Exception:
        conv.log.error("create_appointment failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to "
            "the front desk. One moment please.",
        )

    conv.state.booked_appointment_id = booked["id"]
    conv.write_metric("BOOK_APPOINTMENT_SUCCESSFUL", req["visit_type"])
    appointments.forget_readback(conv, READBACK_KEY)
    known_client = idnv.is_verified(conv)
    # The caller just gave the name and number on this record (the lax ID&V standard), so
    # they can move or cancel it on this call without being asked again.
    if not known_client and not idnv.has_failed(conv):
        idnv.verify_lax(
            conv,
            req["phone"],
            req["name"],
            lookup=lambda phone: api_client.find_clients_by_phone(conv, phone),
        )
    conv.exit_flow()
    when = appointments.say_when(conv, booked["date"], booked["time"])
    first_visit = appointments.attr(conv, "first_visit_info")
    tell = ""
    if first_visit and not known_client:
        tell = f" If this is their first visit with us, also tell them: {first_visit}"
    if req["visit_type"] == "sick_visit":
        tell += (
            " Don't comment on how serious it is, and mention emergency care only if they ask "
            "what to do if things get worse."
        )
    return (
        f"Booked. Tell the caller {booked['pet_name']} is all set for {when}.{tell} Don't repeat "
        "the other details. Then ask if there's anything else."
    )
