from _gen import *  # <AUTO GENERATED>
from functions import consultations, idnv
from functions.changes import (
    move_fields,
    move_key,
    move_question,
    new_change,
    pending,
    reschedule_state,
)


@func_description(
    "Find a new time for the consultation being moved: opening hours, free slots and notice are checked here, and it gives you the question to ask. Call it whenever the caller says when they'd like it, or turns down the time you offered."
)
@func_parameter(
    "date_from",
    "The day they want as YYYY-MM-DD, worked out with the date guide ('Friday', 'the 27th', 'tomorrow'). For a span ('next week'), its first day. Empty for the soonest or unchanged.",
)
@func_parameter(
    "date_to",
    "For a span of days ('next week'), its last day as YYYY-MM-DD. Empty for one day.",
)
@func_parameter(
    "preferred_time",
    "Exactly one of: 'morning', 'afternoon', 'evening' (after 5pm, 'after work'), 'any' (any time, whenever, the soonest), or a specific time as HH:MM 24-hour ('2:30pm' is '14:30'; if they didn't say am or pm and it isn't clear, ask). Empty if not said.",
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
def find_new_time(
    conv: Conversation,
    flow: Flow,
    date_from: str,
    date_to: str,
    preferred_time: str,
    wants_different_time: str,
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "reschedule_consultation")
    booking = consultations.selected(conv)
    if not booking:
        return "First find out which consultation they want to move, then call choose_consultation."
    change = pending(conv) or new_change(booking)

    when, error = consultations.read_when(conv, date_from, date_to, preferred_time)
    if error:
        return f"{error}\n\n{reschedule_state(conv)}"
    change.update(when)
    if consultations.is_true(wants_different_time) and change["offer"]:
        offer = change["offer"]
        change["declined"] = change["declined"] + [f"{offer['date']} {offer['time']}"]
        if len(change["declined"]) >= consultations.MAX_REJECTED_OFFERS:
            conv.state.reschedule = {**change, "offer": None}
            conv.exit_flow()
            return (
                "Say you're sorry none of the times suited; the consultation stays as it is. "
                "Offer to take a message for the team (call start_message if they want one)."
            )

    # The consultation's own slot is never offered back as the new time.
    current = f"{booking['date']} {booking['time']}"
    slot, note = consultations.find_slot(
        conv,
        booking["consultation_type"],
        consultations.asked_days(change["date_from"], change["date_to"]),
        consultations.wanted_time(change["part"], change["time"]),
        declined=change["declined"] + [current],
        ignore_id=booking["id"],
    )
    change["offer"] = slot
    conv.state.reschedule = change
    if not slot:
        return f"{note} The consultation is unchanged.\n\n{reschedule_state(conv)}"

    key = move_key(booking["id"])
    consultations.readback_changes(conv, key, move_fields(conv, slot))
    late = consultations.late_notice_line(conv, booking, moving=True)
    lead = " ".join(x for x in (note, late) if x)
    ask = consultations.ask_yes_no(move_question(conv, booking, slot), lead=lead)
    return (
        f"{ask} On a yes or an 'okay', call reschedule_consultation with caller_confirmed='true'."
        f"\n\n{reschedule_state(conv)}"
    )
