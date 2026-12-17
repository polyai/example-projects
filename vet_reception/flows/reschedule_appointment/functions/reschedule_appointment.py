from datetime import date

from _gen import *  # <AUTO GENERATED>
from flows.reschedule_appointment.functions.find_new_time import (
    move_fields,
    move_question,
    pending,
    readback_key,
    reschedule_state,
)
from functions import api_client, appointments, idnv
from functions.handoff import handoff

ON_YES = "On a yes or an 'okay', call reschedule_appointment again with caller_confirmed='true'."


@func_description(
    "Move the appointment to the time you offered, once the caller has said yes to it. Moves exactly what the caller heard."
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
def reschedule_appointment(
    conv: Conversation,
    flow: Flow,
    slot_date: str,
    slot_time: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "reschedule_appointment")
    appointment = appointments.selected(conv)
    if not appointment:
        return "First find out which appointment they want to move, then call choose_appointment."
    change = pending(conv)
    offer = (change or {}).get("offer")
    if not offer:
        return (
            "No new time has been offered yet. Ask when they'd like to move it to, then call "
            f"find_new_time.\n\n{reschedule_state(conv)}"
        )
    mismatch = appointments.offered_mismatch(slot_date, slot_time, offer)
    if mismatch:
        return mismatch
    if mismatch == "":
        when = appointments.say_when(conv, offer["date"], offer["time"])
        return (
            f"The time you offered is {when}; only that time can be booked. If the caller wants a "
            f"different one, call find_new_time with it.\n\n{reschedule_state(conv)}"
        )

    key = readback_key(appointment["id"])
    question = move_question(conv, appointment, offer)
    if not appointments.readback_is_current(conv, key, move_fields(conv, offer)):
        appointments.readback_changes(conv, key, move_fields(conv, offer))
        return f"NOT MOVED YET. {appointments.ask_yes_no(question)} {ON_YES}"
    if not appointments.is_true(caller_confirmed):
        return appointments.ask_again(question, ON_YES)

    day = date.fromisoformat(offer["date"])
    if offer["time"] not in appointments.open_slots(
        conv, appointment["visit_type"], day, appointment["id"]
    ):
        conv.state.reschedule = {**change, "offer": None}
        return (
            "That time has just gone. Say so and call find_new_time to find another."
            f"\n\n{reschedule_state(conv)}"
        )
    try:
        moved = api_client.move_appointment(
            conv, appointment["id"], offer["date"], offer["time"]
        )
        moved = moved or {**appointment, "date": offer["date"], "time": offer["time"]}
    except Exception:
        conv.log.error("move_appointment failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't move that just now. Let me put you through to the front desk. "
            "One moment please.",
        )

    conv.write_metric("RESCHEDULE_SUCCESSFUL")
    conv.state.reschedule = None
    appointments.forget_readback(conv, key)
    conv.exit_flow()
    what = appointments.short_describe(moved)
    done = (
        f"{what[0].upper()}{what[1:]} is now "
        f"{appointments.say_when(conv, moved['date'], moved['time'])}."
    )
    return f'MOVED. Say: "{done}" Then ask if there\'s anything else.'
