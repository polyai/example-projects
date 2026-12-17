from _gen import *  # <AUTO GENERATED>
from functions import appointments, idnv


def readback_key(appointment_id: str) -> str:
    return f"move:{appointment_id}"


def pending(conv) -> dict | None:
    change = conv.state.reschedule
    appointment = appointments.selected(conv)
    if (
        not isinstance(change, dict)
        or not appointment
        or change.get("appointment_id") != appointment["id"]
    ):
        return None
    return dict(change)


def move_fields(conv, offer: dict | None) -> list[tuple[str, str]]:
    return [
        (
            "when",
            appointments.say_when(conv, offer["date"], offer["time"]) if offer else "",
        )
    ]


def move_question(conv, appointment: dict, offer: dict) -> str:
    """'Shall I move Mochi's checkup to Monday the 2nd at 9am'."""
    when = appointments.short_when(conv, offer["date"], offer["time"])
    return f"Shall I move {appointments.short_describe(appointment)} to {when}"


def reschedule_state(conv) -> str:
    appointment = appointments.selected(conv)
    change = pending(conv) or {}
    lines = ["Task: move an appointment"]
    if appointment:
        lines.append(f"Appointment now: {appointments.describe(conv, appointment)}")
    offer = change.get("offer")
    nxt = "Ask when they'd like to move it to."
    if offer:
        lines.append(
            f"Offered: {appointments.say_when(conv, offer['date'], offer['time'])}"
        )
        nxt = (
            "Wait for the answer to the move, or another day or time. A yes or an 'okay' is a yes. "
            "A hedge or a question back: answer it, then call reschedule_appointment with "
            "caller_confirmed='false' and ask the question it gives."
        )
    return appointments.call_state(conv, lines, nxt)


def reschedule_intro(conv, appointment: dict) -> str:
    """Start the move from the appointment as the caller will hear it."""
    conv.state.reschedule = {
        "appointment_id": appointment["id"],
        "day": "",
        "time": "",
        "offer": None,
        "declined": [],
    }
    return (
        f"{appointments.found_from(conv)}Tell the caller you've found {appointments.describe(conv, appointment)}, in one short "
        "sentence. If they've already said when they'd like to move it to, call find_new_time "
        "with that now; otherwise ask when would suit them.\n\n"
        + reschedule_state(conv)
    )


@func_description(
    "Find a new time for the pet's appointment being moved: opening hours, free slots and notice are checked here, and it gives you the question to ask. Call it whenever the caller says when they'd like it, or turns down the time you offered."
)
@func_parameter(
    "date",
    "The day they want as YYYY-MM-DD (use the date guide); for a span like 'next week', its first day. If nothing is free that day, the nearest later time is offered. Empty for the soonest.",
)
@func_parameter(
    "time",
    "The time they want: morning, afternoon, evening or any; or a specific time as HH:MM 24-hour (2pm is 14:00). Empty for any.",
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
    conv: Conversation, flow: Flow, date: str, time: str, wants_different_time: str
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "reschedule_appointment")
    appointment = appointments.selected(conv)
    if not appointment:
        return "First find out which appointment they want to move, then call choose_appointment."
    change = pending(conv)
    if change is None:
        change = {
            "appointment_id": appointment["id"],
            "day": "",
            "time": "",
            "offer": None,
            "declined": [],
        }

    problem = appointments.take_when(conv, change, date, time)
    if problem:
        return problem
    if appointments.is_true(wants_different_time) and change["offer"]:
        offer = change["offer"]
        change["declined"] = change["declined"] + [f"{offer['date']} {offer['time']}"]
        if len(change["declined"]) >= appointments.MAX_REJECTED_OFFERS:
            conv.state.reschedule = {**change, "offer": None}
            conv.exit_flow()
            return (
                "Say you're sorry none of the times suited; the appointment stays as "
                "it is. Offer to take a message for the clinic team (call start_message if they "
                "want one)."
            )

    # The appointment's own slot is never offered back as the new time.
    current = f"{appointment['date']} {appointment['time']}"
    slot, note = appointments.slot_for(
        conv,
        appointment["visit_type"],
        change,
        declined=change["declined"] + [current],
        ignore_id=appointment["id"],
    )
    change["offer"] = slot
    conv.state.reschedule = change
    if not slot:
        return f"{note} The appointment is unchanged.\n\n{reschedule_state(conv)}"

    key = readback_key(appointment["id"])
    appointments.readback_changes(conv, key, move_fields(conv, slot))
    lead = " ".join(
        x for x in (note, appointments.late_notice_line(conv, appointment)) if x
    )
    ask = appointments.ask_yes_no(move_question(conv, appointment, slot), lead=lead)
    return (
        f"{ask} On a yes or an 'okay', call reschedule_appointment with caller_confirmed='true'."
        f"\n\n{reschedule_state(conv)}"
    )
