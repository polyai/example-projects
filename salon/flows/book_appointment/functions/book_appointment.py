from datetime import date

from _gen import *  # <AUTO GENERATED>
from flows.book_appointment.functions.find_appointment_time import (
    READBACK_KEY,
    book_question,
    booking_fields,
    booking_request,
    confirm_booking,
    first_color,
    offer_or_question,
    request_state,
    save,
)
from functions import api_client, bookings, dates, idnv, patch_test
from functions.handoff import handoff

ON_YES = (
    "On a yes or an 'okay', call book_appointment again with caller_confirmed='true'."
)


@func_description(
    "Book the service, once the caller has said yes to the question. Books exactly what the caller heard; if anything changed since, it asks again first."
)
@func_parameter(
    "slot_date", "The date of the time you offered, YYYY-MM-DD. Empty if none."
)
@func_parameter("slot_time", "The time you offered, 24-hour HH:MM. Empty if none.")
@func_parameter(
    "stylist",
    "The stylist of the time you offered, lowercase, e.g. 'nadia'. Empty if none.",
)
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
    stylist: str,
    caller_confirmed: str,
):
    if conv.state.booked_booking_id:
        return (
            "This booking is already made; don't book it again. For another service, call "
            "start_booking. Otherwise ask if there's anything else."
        )
    req = booking_request(conv)
    offer = req.get("offer")
    if not offer:
        return (
            "No time has been offered yet. Call find_appointment_time first."
            f"\n\n{request_state(conv)}"
        )
    asked_day = dates.iso(slot_date)
    asked_time = dates.hhmm(slot_time)
    asked_stylist = bookings.parse_stylist(stylist)
    if (
        (asked_day and asked_day.isoformat() != offer["date"])
        or (asked_time and asked_time.strftime("%H:%M") != offer["time"])
        or (
            asked_stylist not in ("", "any", "unknown")
            and asked_stylist != offer["stylist"]
        )
    ):
        return (
            f"The time you offered is {bookings.say_when(conv, offer['date'], offer['time'])} with "
            f"{bookings.stylist_name(offer['stylist'])}; only that can be booked. If the caller "
            "wants something different, call find_appointment_time with it."
            f"\n\n{request_state(conv)}"
        )
    if not req["name"] or not req["phone"]:
        return offer_or_question(conv, req)

    if not bookings.readback_is_current(conv, READBACK_KEY, booking_fields(conv, req)):
        return f"NOT BOOKED YET. {confirm_booking(conv, req)} {ON_YES}\n\n{request_state(conv)}"
    question = book_question(conv, req)
    if not bookings.is_true(caller_confirmed):
        return bookings.ask_again(question, ON_YES)

    # Re-check the time is still free before writing anything.
    day = date.fromisoformat(offer["date"])
    if offer["time"] not in bookings.open_starts(
        conv, req["service"], offer["stylist"], day, first_color(req)
    ):
        slot, note = bookings.find_slot(
            conv, req["service"], req["stylist"], req["day"], req["time"],
            first_color=first_color(req), declined=req["declined"],
        )  # fmt: skip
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
            req["service"],
            offer["stylist"],
            offer["date"],
            offer["time"],
            first_color(req),
        )
    except Exception:
        conv.log.error("create_booking failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to "
            "the salon team. One moment please.",
        )

    conv.state.booked_booking_id = booked["id"]
    conv.write_metric("BOOKING_SUCCESSFUL", req["service"])
    bookings.forget_readback(conv, READBACK_KEY)
    # The caller just gave the name and number on this booking (the lax ID&V standard), so
    # they can move or cancel it on this call without being asked again.
    if not idnv.is_verified(conv) and not idnv.has_failed(conv):
        idnv.verify_lax(
            conv,
            req["phone"],
            req["name"],
            lookup=lambda phone: api_client.find_clients_by_phone(conv, phone),
        )
    conv.exit_flow()
    when = bookings.say_when(conv, booked["date"], booked["time"])
    if not when.startswith(("today", "tomorrow")):
        when = f"on {when}"
    done = (
        f"You're all set for {bookings.a_label(booked['service'])} with "
        f"{bookings.stylist_name(booked['stylist'])} {when}."
    )
    if req["phone_from_caller_id"]:
        done += " We have the number you're calling from."
    if first_color(req):
        done += " " + patch_test.tell(conv, booked["date"], booked["time"])
    return f'BOOKED: the appointment is in the book. Say: "{done}" Then ask if there\'s anything else.'
