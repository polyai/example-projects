from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions import api_client, consultations, dates, idnv
from functions.changes import (
    move_fields,
    move_key,
    move_question,
    pending,
    reschedule_state,
)
from functions.handoff import handoff

ON_YES = "On a yes or an 'okay', call reschedule_consultation again with caller_confirmed='true'."


@func_description(
    "Move the consultation to the time you offered, once the caller has said yes to it. Moves exactly what the caller heard."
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
def reschedule_consultation(
    conv: Conversation,
    flow: Flow,
    slot_date: str,
    slot_time: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "reschedule_consultation")
    booking = consultations.selected(conv)
    if not booking:
        return "First find out which consultation they want to move, then call choose_consultation."
    change = pending(conv)
    offer = (change or {}).get("offer")
    if not offer:
        return (
            "No new time has been offered yet. Ask when they'd like to move it to, then call "
            f"find_new_time.\n\n{reschedule_state(conv)}"
        )
    asked_day, asked_time = dates.iso(slot_date), dates.hhmm(slot_time)
    if (asked_day and asked_day.isoformat() != offer["date"]) or (
        asked_time and asked_time.strftime("%H:%M") != offer["time"]
    ):
        when = consultations.say_when(conv, offer["date"], offer["time"])
        return (
            f"The time you offered is {when}; only that time can be booked. If the caller wants a "
            f"different one, call find_new_time with it.\n\n{reschedule_state(conv)}"
        )

    key = move_key(booking["id"])
    question = move_question(conv, booking, offer)
    if not consultations.readback_is_current(conv, key, move_fields(conv, offer)):
        consultations.readback_changes(conv, key, move_fields(conv, offer))
        return f"NOT MOVED YET. {consultations.ask_yes_no(question)} {ON_YES}"
    if not consultations.is_true(caller_confirmed):
        return consultations.ask_again(question, ON_YES)

    day = date.fromisoformat(offer["date"])
    if offer["time"] not in consultations.open_slots(
        conv, booking["consultation_type"], day, booking["id"]
    ):
        conv.state.reschedule = {**change, "offer": None}
        return (
            "That time has just gone. Say so and call find_new_time to find another."
            f"\n\n{reschedule_state(conv)}"
        )
    late = consultations.is_late_notice(conv, booking)
    try:
        moved = api_client.move_booking(
            conv, booking["id"], offer["date"], offer["time"]
        )
        moved = moved or {**booking, "date": offer["date"], "time": offer["time"]}
        if late:
            api_client.send_deposit_link(
                conv,
                booking["id"],
                booking["phone"],
                consultations.deposit_dollars(conv),
            )
    except Exception:
        conv.log.error("move_booking failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't move that just now. Let me put you through to the front desk. "
            "One moment please.",
        )

    conv.write_metric("RESCHEDULE_SUCCESSFUL")
    conv.state.reschedule = None
    consultations.forget_readback(conv, key)
    conv.exit_flow()
    if late:
        deposit = " We'll text you a link for the new deposit."
    else:
        deposit = (
            " Your deposit moves with it."
            if consultations.deposit_dollars(conv)
            else ""
        )
    done = (
        f"Your {consultations.label(moved['consultation_type'])} is now "
        f"{consultations.say_when(conv, moved['date'], moved['time'])}.{deposit}"
    )
    return f'MOVED. Say: "{done}" Then ask if there\'s anything else.'
