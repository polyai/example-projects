from datetime import date

import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from flows.book_service.functions.find_service_time import (
    READBACK_KEY,
    book_question,
    booking_fields,
    booking_request,
    confirm_booking,
    find_slot,
    how_text,
    missing_details,
    missing_job,
    offer_or_question,
    request_state,
    save,
)
from functions import api_client, dates
from functions.handoff import transfer as handoff
from functions.start_tow_in import begin_tow_in

ON_YES = "On a yes or an 'okay', call book_service again with caller_confirmed='true'."


@func_description(
    "Book the service, once the caller has said yes to the question. Books exactly what the caller heard; if anything changed since, it asks again first."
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
def book_service(
    conv: Conversation,
    flow: Flow,
    slot_date: str,
    slot_time: str,
    caller_confirmed: str,
):
    if conv.state.do_not_drive_sign:
        return begin_tow_in(conv, conv.state.do_not_drive_sign, "")
    if conv.state.booked_text:
        return (
            f'Already booked; don\'t book it again. Say: "{conv.state.booked_text}" For another '
            "service, call start_booking. Otherwise ask if there's anything else."
        )
    req = booking_request(conv)
    offer = req.get("offer")
    if missing_job(req) or not offer:
        return f"No time has been offered yet. Call find_service_time first.\n\n{request_state(conv)}"
    asked_day = dates.iso(slot_date)
    asked_time = dates.hhmm(slot_time)
    if str(slot_date or "").strip() and not asked_day:
        return dates.NOT_A_DATE
    if str(slot_time or "").strip() and not asked_time:
        return dates.NOT_A_TIME
    if (asked_day and asked_day.isoformat() != offer["date"]) or (
        asked_time and asked_time.strftime("%H:%M") != offer["time"]
    ):
        when = shop.say_when(conv, offer["date"], offer["time"])
        return (
            f"The time you offered is {when}; only that time can be booked. If the caller wants a "
            f"different one, call find_service_time with it.\n\n{request_state(conv)}"
        )
    if missing_details(req):
        return offer_or_question(conv, req)

    if not shop.readback_is_current(conv, READBACK_KEY, booking_fields(conv, req)):
        return f"NOT BOOKED YET. {confirm_booking(conv, req)} {ON_YES}\n\n{request_state(conv)}"
    question = book_question(conv, req)
    if not shop.is_true(caller_confirmed):
        return shop.ask_again(question, ON_YES)

    # Re-check the slot is still free before writing anything.
    if offer["time"] not in shop.open_slots(conv, date.fromisoformat(offer["date"])):
        slot, note = find_slot(conv, req)
        req["offer"] = slot
        save(conv, req)
        if not slot:
            return f"That time has just gone. {note}\n\n{request_state(conv)}"
        return offer_or_question(conv, req, "That time has just gone.")

    try:
        booked = api_client.create_booking(
            conv,
            {
                "kind": "service",
                "service": req["service"],
                "arrival": req["arrival"],
                "ride": req["ride"] or "none",
                "vehicle": req["vehicle"],
                "concern": req["concern"],
                "name": req["name"],
                "phone": req["phone"],
                "date": offer["date"],
                "time": offer["time"],
            },
        )
    except Exception:
        conv.log.error("create_booking failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "service desk. One moment please.",
        )

    conv.state.booked_id = booked["id"]
    conv.write_metric("BOOK_SERVICE_SUCCESSFUL", req["service"])
    shop.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    when = shop.short_when(conv, booked["date"], booked["time"]).removeprefix("on ")
    s = req["service"]
    done = (
        f"You're all set: {shop.article(s)} {shop.label(s)} {how_text(req)} {when}. Your booking "
        f"code is {shop.say_code(booked['code'])}."
    )
    if req["ride"] == "loaner":
        done += " Please bring your licence and proof of insurance for the loaner."
    conv.state.booked_text = done
    return (
        f"BOOKED. Say: \"{done}\" Then ask if there's anything else; don't repeat the other "
        "details. For another service, call start_booking."
    )
