from _gen import *  # <AUTO GENERATED>
from functions import consultations, dates
from functions.booking import booking_request, offer_or_question, request_state, save


@func_description(
    "Find a time for the consultation the caller wants: the consultation type, opening hours, free slots and how far ahead are checked here, and it offers one time. Call it whenever they say what they'd like to address, a day or a time of day, or turn down the time you offered. The client's name, mobile and age go to update_client_details."
)
@func_parameter(
    "consultation_type",
    "Exactly one of: 'injectables' (wrinkle-relaxing injections such as Botox, Dysport or Xeomin, and fillers for lips, cheeks or lines), 'laser' (laser hair removal, IPL photofacial, laser resurfacing; IPL is laser, not a facial) or 'skin' (facials, peels, microneedling, acne care). Choose it from what the caller asked for; never suggest one. Empty if it isn't clear which one they mean.",
)
@func_parameter(
    "concern", "What the caller wants to address, in their words. Empty if not said."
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
def find_consultation_time(
    conv: Conversation,
    flow: Flow,
    consultation_type: str,
    concern: str,
    date_from: str,
    date_to: str,
    preferred_time: str,
    wants_different_time: str,
):
    if conv.state.booked_id:
        return (
            "This consultation is already booked. For another one, call start_booking; to move "
            "it, call start_reschedule."
        )

    req = booking_request(conv)
    before = (req["type"], req["date_from"], req["date_to"], req["part"], req["time"])
    if not dates.blank(consultation_type):
        kind = consultations.kind_of(consultation_type)
        if not kind:
            return (
                "consultation_type must be exactly 'injectables', 'laser' or 'skin'. If it isn't "
                "clear which they mean, ask: injectables, laser or a skin treatment. Never "
                f"suggest one.\n\n{request_state(conv)}"
            )
        req["type"] = kind
    text = " ".join(str(concern or "").split())
    if not dates.blank(text):
        req["concern"] = text
    when, error = consultations.read_when(conv, date_from, date_to, preferred_time)
    if error:
        return f"{error}\n\n{request_state(conv)}"
    req.update(when)

    if not req["type"]:
        save(conv, req)
        lead = (
            "Ask which they mean: injectables, laser or a skin treatment. Never suggest one."
            if req["concern"]
            else "Ask what they'd like to address."
        )
        return f"{lead} Then call find_consultation_time with their answer.\n\n{request_state(conv)}"
    if not (req["date_from"] or req["part"] or req["time"] or req["time_asked"]):
        # Ask once for a day and a time of day; any answer (even "whenever") then searches.
        req["time_asked"] = True
        save(conv, req)
        return (
            "Acknowledge their choice in a few words, without explaining it. Then ask, in one "
            "short question, what day and time of day suit them (morning, afternoon or "
            "evening), and call find_consultation_time with their answer."
            f"\n\n{request_state(conv)}"
        )

    notes = []
    rejected = consultations.is_true(wants_different_time) and bool(req["offer"])
    if rejected:
        offer = req["offer"]
        req["declined"] = req["declined"] + [f"{offer['date']} {offer['time']}"]
        conv.write_metric("OFFERED_TIME_REJECTED")
        if len(req["declined"]) >= consultations.MAX_REJECTED_OFFERS:
            req["offer"] = None
            save(conv, req)
            conv.exit_flow()
            return (
                "Say you're sorry none of the times suited, and offer to take a message for the "
                "team (call start_message if they want one)."
            )

    changed = before != (
        req["type"],
        req["date_from"],
        req["date_to"],
        req["part"],
        req["time"],
    )
    if changed or rejected or not req["offer"]:
        slot, note = consultations.find_slot(
            conv,
            req["type"],
            consultations.asked_days(req["date_from"], req["date_to"]),
            consultations.wanted_time(req["part"], req["time"]),
            declined=req["declined"],
        )
        if note:
            notes.append(note)
        if not slot:
            req["offer"] = None
            save(conv, req)
            return " ".join(notes) + f"\n\n{request_state(conv)}"
        req["offer"] = slot
        conv.write_metric("TIME_OFFERED")
    save(conv, req)
    return offer_or_question(conv, req, " ".join(notes))
