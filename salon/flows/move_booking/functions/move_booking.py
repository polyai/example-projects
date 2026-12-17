from datetime import date

from _gen import *  # <AUTO GENERATED>
from flows.move_booking.functions.find_new_time import (
    move_fields,
    move_question,
    move_state,
    pending,
    readback_key,
)
from functions import api_client, bookings, dates, idnv
from functions.handoff import handoff

ON_YES = "On a yes or an 'okay', call move_booking again with caller_confirmed='true'."


@func_description(
    "Move the booking to the time you offered, once the caller has said yes to it. Moves exactly what the caller heard."
)
@func_parameter(
    "slot_date", "The date of the new time you offered, YYYY-MM-DD. Empty if none."
)
@func_parameter("slot_time", "The new time you offered, 24-hour HH:MM. Empty if none.")
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, moving that now.", 3), ("Just a moment.", 3)],
)
def move_booking(
    conv: Conversation,
    flow: Flow,
    slot_date: str,
    slot_time: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "move_booking")
    booking = bookings.selected(conv)
    if not booking:
        return (
            "First find out which booking they want to move, then call choose_booking."
        )
    change = pending(conv)
    offer = (change or {}).get("offer")
    if not offer:
        return (
            "No new time has been offered yet. Ask when they'd like to move it to, then call "
            f"find_new_time.\n\n{move_state(conv)}"
        )
    asked_day = dates.iso(slot_date)
    asked_time = dates.hhmm(slot_time)
    if (asked_day and asked_day.isoformat() != offer["date"]) or (
        asked_time and asked_time.strftime("%H:%M") != offer["time"]
    ):
        when = bookings.say_when(conv, offer["date"], offer["time"])
        return (
            f"The time you offered is {when}; only that time can be booked. If the caller wants a "
            f"different one, call find_new_time with it.\n\n{move_state(conv)}"
        )

    key = readback_key(booking["id"])
    question = move_question(conv, booking, offer)
    if not bookings.readback_is_current(conv, key, move_fields(conv, offer)):
        bookings.readback_changes(conv, key, move_fields(conv, offer))
        return f"NOT MOVED YET. {bookings.ask_yes_no(question)} {ON_YES}"
    if not bookings.is_true(caller_confirmed):
        return bookings.ask_again(question, ON_YES)

    day = date.fromisoformat(offer["date"])
    if offer["time"] not in bookings.open_starts(
        conv, booking["service"], booking["stylist"], day, bool(booking.get("first_color")),
        booking["id"],
    ):  # fmt: skip
        conv.state.move = {**change, "offer": None}
        return (
            "That time has just gone. Say so and call find_new_time to find another."
            f"\n\n{move_state(conv)}"
        )
    try:
        moved = api_client.move_booking(
            conv, booking["id"], offer["date"], offer["time"]
        )
        moved = moved or {**booking, "date": offer["date"], "time": offer["time"]}
    except Exception:
        conv.log.error("move_booking failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't move that just now. Let me put you through to the salon team. "
            "One moment please.",
        )

    conv.write_metric("MOVE_SUCCESSFUL")
    conv.state.move = None
    bookings.forget_readback(conv, key)
    conv.exit_flow()
    done = (
        f"Your {bookings.label(moved['service'])} with {bookings.stylist_name(moved['stylist'])} "
        f"is now {bookings.say_when(conv, moved['date'], moved['time'])}."
    )
    return f'MOVED: the booking is changed. Say: "{done}" Then ask if there\'s anything else.'
