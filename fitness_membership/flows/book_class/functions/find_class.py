from _gen import *  # <AUTO GENERATED>
from functions import booking, gym


@func_description(
    "Find a class to offer: the timetable, the booking window, the opening hours and what a member's plan covers are checked here, and it offers one class. Call it whenever the caller says spin or yoga, a day or a time, or turns down the class you offered."
)
@func_parameter(
    "class_type",
    "'spin', 'yoga', or 'other' for any other class (pilates, boxing). Empty if not said.",
)
@func_parameter(
    "date_from",
    "The day they want as YYYY-MM-DD, worked out from the date guide; for a span ('this weekend', 'next week') its first day. If what they said could be more than one day, ask first. 'any' if they now want any day or the soonest. Empty if they didn't say a day.",
)
@func_parameter(
    "date_to",
    "The last day of a span they asked for, YYYY-MM-DD ('this weekend': the Sunday). Empty for a single day or the soonest.",
)
@func_parameter(
    "time_of_day",
    "'morning', 'afternoon', 'evening' or 'any'. Empty if they gave an exact time or none.",
)
@func_parameter(
    "at_time",
    "An exact start time they asked for, as 24-hour HH:MM (6pm is 18:00). If they didn't say am or pm and it isn't clear, ask. Empty if none.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the class you offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check the timetable.", 3), ("One more moment.", 3)],
)
def find_class(
    conv: Conversation,
    flow: Flow,
    class_type: str,
    date_from: str,
    date_to: str,
    time_of_day: str,
    at_time: str,
    wants_different_time: str,
):
    if conv.state.booked_class_id:
        return (
            "This class is already booked. For another class, call start_booking. Otherwise ask "
            "if there's anything else."
        )
    req = booking.booking_request(conv)
    before = (req["class_type"], req["days"], req["wanted"])
    asked = gym.parse_class_type(class_type)
    if str(class_type or "").strip() and not asked:
        return (
            "class_type must be 'spin', 'yoga' or 'other' (any other class). Call find_class "
            f"again with one of those.\n\n{booking.request_state(conv)}"
        )
    days, wanted, error = gym.when_wanted(
        conv, date_from, date_to, time_of_day, at_time
    )
    if error:
        return f"{error}\n\n{booking.request_state(conv)}"
    if asked:
        req["class_type"] = asked
    if days is not None:
        req["days"] = days
    if wanted is not None:
        req["wanted"] = wanted

    rejected = gym.is_true(wants_different_time) and bool(req["offer"])
    if rejected:
        offer = req["offer"]
        req["declined"] = req["declined"] + [f"{offer['date']} {offer['time']}"]
        conv.write_metric("OFFERED_CLASS_REJECTED")
        if len(req["declined"]) >= gym.MAX_REJECTED_OFFERS:
            req["offer"] = None
            booking.save(conv, req)
            conv.exit_flow()
            return (
                "Say you're sorry none of the classes suited, and offer to take a message for the "
                "club team (call start_message if they want one)."
            )

    changed = before != (req["class_type"], req["days"], req["wanted"])
    return booking.advance(conv, req, [], search=changed or rejected)
