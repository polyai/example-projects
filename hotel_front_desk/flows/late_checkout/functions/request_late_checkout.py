from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, hours, idnv, in_house, policy, stays
from functions.handoff import required_handoff as handoff

READBACK_KEY = "late_checkout"


def checkout_question(conv, day: date, hhmm: str, fee: int) -> str:
    """'Shall I move your checkout to noon tomorrow, at no charge'."""
    charge = (
        "at no charge"
        if not fee
        else f"for {policy.say_late_checkout_fee(conv, fee)} on the room"
    )
    return (
        f"Shall I move your checkout to {hours.say_time(hhmm)} {stays.short_date(conv, day)}, "
        f"{charge}"
    )


def late_state(conv, day: date, wanted: str) -> str:
    return stays.call_state(
        conv,
        [
            "Task: late checkout",
            f"Checkout day: {stays.say_date(conv, day)}",
            "Time asked for: " + (hours.say_time(wanted) if wanted else "not said"),
        ],
        "Wait for the answer. A yes or an acknowledgement ('okay', 'sure') is a yes: "
        "call request_late_checkout with caller_confirmed='true'. A hedge or a question back: answer "
        "or wait, then call request_late_checkout with caller_confirmed='false' and ask the question "
        "it gives.",
    )


@func_description(
    "Set a late checkout for the guest staying now. Call it whenever the caller gives or corrects their room number or the checkout time; it checks the rules, gives you the question, and sets the checkout when called again after a yes."
)
@func_parameter(
    "room_number",
    "The room number the caller said, as digits, e.g. '214'. Empty if not said.",
)
@func_parameter(
    "checkout_time",
    "The checkout time they asked for, as HH:MM, 24-hour, e.g. '12:00' for noon, '14:00' for 2pm (if they didn't say am or pm and it isn't clear, ask). Empty if they haven't said a time.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def request_late_checkout(
    conv: Conversation,
    flow: Flow,
    room_number: str,
    checkout_time: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "late_checkout")
    stay = stays.stay_in_house(conv)
    if not stay:
        return in_house.no_stay(conv, "late_checkout")
    if conv.state.late_checkout_done:
        return (
            f'Already set; don\'t set it again. Say: "{conv.state.late_checkout_done}"'
        )
    if not stays.blank(room_number) or not conv.state.room_checked:
        problem = in_house.check_room(conv, room_number, "request_late_checkout")
        if problem:
            return problem
        conv.state.room_checked = True

    day = date.fromisoformat(stay["checkout"])
    weekend = day.weekday() in stays.WEEKEND_CHECKOUT_DAYS
    at = dates.hhmm(checkout_time)
    if not stays.blank(checkout_time) and at is None:
        return dates.NOT_A_TIME
    wanted = at.strftime("%H:%M") if at else ""
    checkout = policy.checkout_time(conv)
    free_until = policy.late_checkout_free_until(conv)
    latest = policy.late_checkout_latest(conv)
    late_fee = policy.late_checkout_fee(conv)
    regular = stays.minutes(checkout)
    free = stays.minutes(free_until)
    paid = stays.minutes(latest)
    if not wanted:
        wanted = free_until
    asked = stays.minutes(wanted)
    if asked <= regular:
        return (
            f"Regular checkout is {hours.say_time(checkout)} on "
            f"{stays.say_date(conv, day)}, so there's nothing to change. Tell the caller, and ask "
            "if they'd like a later time."
        )
    weekend_latest = policy.weekend_late_checkout_latest(conv) if weekend else ""
    if weekend_latest and asked > min(stays.minutes(weekend_latest), paid):
        cap = weekend_latest if stays.minutes(weekend_latest) <= paid else latest
        if stays.minutes(cap) <= regular:
            return (
                f"Checkout is {stays.say_date(conv, day)}, and at weekends there's no late "
                f"checkout: checkout is {hours.say_time(checkout)}. Tell the caller."
            )
        cost = (
            "at no charge"
            if stays.minutes(cap) <= free
            else f"for {policy.say_late_checkout_fee(conv, late_fee)} on the room"
        )
        return (
            f"Checkout is {stays.say_date(conv, day)}, and at weekends the latest is "
            f"{hours.say_time(cap)}, {cost}. Say so and ask if that "
            f"works; if yes, call request_late_checkout with checkout_time '{cap}'."
        )
    if asked > paid:
        return (
            f"The latest checkout by phone is {hours.say_time(latest)} for "
            f"{policy.say_late_checkout_fee(conv, late_fee)} on the room, or "
            f"{hours.say_time(free_until)} "
            "at no charge. Ask which they'd like, then call request_late_checkout with it."
        )
    fee = 0 if asked <= free else late_fee
    question = checkout_question(conv, day, wanted, fee)
    fields = [("time", wanted), ("fee", str(fee)), ("day", day.isoformat())]
    on_yes = (
        f"On a yes or an 'okay', call request_late_checkout again with checkout_time '{wanted}' "
        "and "
        "caller_confirmed='true'."
    )
    if not stays.readback_is_current(conv, READBACK_KEY, fields):
        stays.readback_changes(conv, READBACK_KEY, fields)
        offer = (
            ""
            if not stays.blank(checkout_time)
            else f"They didn't say a time: offer {hours.say_time(free_until)}, the free option. "
        )
        return (
            f"NOT SET YET. {offer}{stays.ask_yes_no(question)} {on_yes}\n\n"
            + late_state(conv, day, wanted)
        )
    if not stays.is_true(caller_confirmed):
        return stays.ask_again(question, on_yes, "request_late_checkout")

    try:
        api_client.set_checkout_time(conv, stay["id"], wanted)
    except Exception:
        conv.log.error("set_checkout_time failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't change that just now. Let me put you through to the front "
            "desk. One moment please.",
        )
    charge = (
        "at no charge"
        if not fee
        else f"with {policy.say_late_checkout_fee(conv, fee)} added to the room"
    )
    done = f"Done: your checkout is now {hours.say_time(wanted)} {stays.say_date(conv, day)}, {charge}."
    conv.state.late_checkout_done = done
    stays.forget_readback(conv, READBACK_KEY)
    conv.write_metric("LATE_CHECKOUT_SET", wanted)
    conv.exit_flow()
    return f'SET: the new checkout time is saved. Say: "{done}" Then ask if there\'s anything else.'
