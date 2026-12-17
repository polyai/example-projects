from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions import api_client, booking, dates, gym, idnv, policy
from functions.handoff import required_handoff as handoff


@func_description(
    "Book the class, once the caller has said yes to the question. Books exactly what the caller heard; if anything changed since, it asks again first."
)
@func_parameter(
    "class_date", "The date of the class you offered, YYYY-MM-DD. Empty if none."
)
@func_parameter(
    "class_time", "The start time you offered, 24-hour HH:MM. Empty if none."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, booking that for you now.", 3), ("Just a moment.", 3)],
)
def book_class(
    conv: Conversation,
    flow: Flow,
    class_date: str,
    class_time: str,
    caller_confirmed: str,
):
    if conv.state.booked_class_id:
        return (
            "This class is already booked; don't book it again. For another class, call "
            "start_booking. Otherwise ask if there's anything else."
        )
    req = booking.booking_request(conv)
    offer = req.get("offer")
    if not offer:
        return f"No class has been offered yet. Call find_class first.\n\n{booking.request_state(conv)}"
    asked_day = dates.iso(class_date)
    asked_time = dates.hhmm(class_time)
    if (asked_day and asked_day.isoformat() != offer["date"]) or (
        asked_time and asked_time.strftime("%H:%M") != offer["time"]
    ):
        when = gym.say_when(conv, offer["date"], offer["time"])
        return (
            f"The class you offered is {when}; only that one can be booked. If the caller wants a "
            f"different one, call find_class with it.\n\n{booking.request_state(conv)}"
        )
    if booking.missing_details(conv, req) or (
        req["member"] == "yes" and not idnv.is_verified(conv)
    ):
        return booking.advance(conv, req, [], search=False)

    if not gym.readback_is_current(
        conv, booking.READBACK_KEY, booking.booking_fields(conv, req)
    ):
        return (
            f"NOT BOOKED YET. {booking.confirm_booking(conv, req)} {booking.ON_YES}"
            f"\n\n{booking.request_state(conv)}"
        )
    question = booking.book_question(conv, req)
    if not gym.is_true(caller_confirmed):
        return gym.ask_again(question, booking.ON_YES, "book_class")

    # Re-check the class is still bookable before writing anything.
    day = date.fromisoformat(offer["date"])
    member = idnv.customer(conv)
    plan = (member or {}).get("plan", "")
    if not gym.bookable(
        conv, req["class_type"], day, offer["time"]
    ) or not gym.plan_covers(plan, day, offer["time"]):
        return booking.advance(
            conv, req, ["That class can't be booked any more."], search=True
        )
    trial = not member
    if trial:
        blocked = booking.trial_blocked(conv, req)
        if blocked:
            return f"{blocked}\n\n{booking.request_state(conv)}"

    try:
        booked = api_client.book_class(
            conv,
            {
                "class_type": req["class_type"],
                "date": offer["date"],
                "time": offer["time"],
                "trial": trial,
                "member_id": (member or {}).get("id", ""),
                "name": req["name"],
                "phone": req["phone"],
            },
        )
    except Exception:
        conv.log.error("book_class failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "front desk. One moment please.",
        )

    conv.state.booked_class_id = booked["id"]
    conv.write_metric("BOOK_CLASS_SUCCESSFUL", "trial" if trial else "member")
    gym.forget_readback(conv, booking.READBACK_KEY)
    conv.exit_flow()
    when = gym.full_when(conv, booked["date"], booked["time"])
    what = f"a trial {booked['class_type']} class" if trial else booked["class_type"]
    first_visit = policy.first_visit(conv) if trial else ""
    done = f"You're all set for {what} {when}." + (
        f" {first_visit}" if first_visit else ""
    )
    return (
        f'BOOKED: Say: "{done}" Then ask if there\'s anything else; if they want another class, '
        "call start_booking. Don't repeat the details."
    )
