from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions import api_client, consultations, dates, idnv
from functions.booking import (
    READBACK_KEY,
    book_question,
    booking_fields,
    booking_request,
    confirm_booking,
    missing_detail,
    offer_or_question,
    request_state,
    save,
)
from functions.handoff import handoff

ON_YES = (
    "On a yes or an 'okay', call book_consultation again with caller_confirmed='true'."
)


@func_description(
    "Book the consultation, once the caller has said yes to the question. Books exactly what the caller heard; if anything changed since, it asks again first."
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
def book_consultation(
    conv: Conversation,
    flow: Flow,
    slot_date: str,
    slot_time: str,
    caller_confirmed: str,
):
    if conv.state.booked_id:
        return (
            "This consultation is already booked; don't book it again. For another one, call "
            "start_booking. Otherwise ask if there's anything else."
        )
    req = booking_request(conv)
    offer = req.get("offer")
    if not offer:
        return (
            "No time has been offered yet. Call find_consultation_time first."
            f"\n\n{request_state(conv)}"
        )
    asked_day, asked_time = dates.iso(slot_date), dates.hhmm(slot_time)
    if (asked_day and asked_day.isoformat() != offer["date"]) or (
        asked_time and asked_time.strftime("%H:%M") != offer["time"]
    ):
        when = consultations.say_when(conv, offer["date"], offer["time"])
        return (
            f"The time you offered is {when}; only that time can be booked. If the caller wants a "
            f"different one, call find_consultation_time with it.\n\n{request_state(conv)}"
        )
    if missing_detail(req):
        return offer_or_question(conv, req)

    if not consultations.readback_is_current(
        conv, READBACK_KEY, booking_fields(conv, req)
    ):
        return f"NOT BOOKED YET. {confirm_booking(conv, req)} {ON_YES}\n\n{request_state(conv)}"
    question = book_question(conv, req)
    if not consultations.is_true(caller_confirmed):
        return consultations.ask_again(question, ON_YES)

    # Re-check the slot is still free before writing anything.
    day = date.fromisoformat(offer["date"])
    if offer["time"] not in consultations.open_slots(conv, req["type"], day):
        slot, note = consultations.find_slot(
            conv,
            req["type"],
            consultations.asked_days(req["date_from"], req["date_to"]),
            consultations.wanted_time(req["part"], req["time"]),
            declined=req["declined"],
        )
        req["offer"] = slot
        save(conv, req)
        if not slot:
            return f"That time has just gone. {note}\n\n{request_state(conv)}"
        return offer_or_question(conv, req, "That time has just gone.")

    first, _, last = req["name"].partition(" ")
    try:
        booked = api_client.create_booking(
            conv,
            {"first_name": first, "last_name": last, "phone": req["phone"]},
            req["type"],
            req["concern"],
            offer["date"],
            offer["time"],
        )
        deposit = consultations.deposit_dollars(conv)
        if deposit:
            api_client.send_deposit_link(conv, booked["id"], req["phone"], deposit)
    except Exception:
        conv.log.error("create_booking failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to "
            "the front desk. One moment please.",
        )

    conv.state.booked_id = booked["id"]
    conv.write_metric("BOOK_CONSULTATION_SUCCESSFUL", req["type"])
    consultations.forget_readback(conv, READBACK_KEY)
    # The caller just gave the name and number on this record (the lax ID&V standard), so
    # they can move or cancel it on this call without being asked again.
    if not idnv.is_verified(conv) and not idnv.has_failed(conv):
        idnv.verify_lax(
            conv,
            req["phone"],
            req["name"],
            lookup=lambda phone: api_client.find_clients_by_phone(conv, phone),
        )
    conv.exit_flow()
    when = consultations.say_when(conv, booked["date"], booked["time"])
    done = (
        f"You're all set for your {consultations.label(booked['consultation_type'])} "
        f"{consultations.on_when(when)}."
    )
    if not deposit:
        return f'BOOKED. Say: "{done}" Then ask if there\'s anything else.'
    return (
        f"BOOKED: the {deposit}-dollar deposit link is texted to their "
        f'mobile. Say: "{done}" Then ask if there\'s anything else. Mention the deposit link only '
        "if they ask about the deposit or payment, and don't repeat the details."
    )
