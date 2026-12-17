from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, contact, dates, holds, policy, venue
from functions.handoff import required_handoff


@func_description(
    "The tentative hold. Call it as soon as the caller asks for the hold, and whenever they give or correct their name or number: it asks for what's missing, then gives you the yes-or-no question. Called again once the caller agrees, it places exactly what the caller heard."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A phone number the caller gave THIS time, as digits, e.g. '6145550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "use_calling_number",
    "'true' if the caller said to use the number they're calling from. Otherwise 'false'.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'sounds good', 'go on'), is agreement. 'Hmm', 'I think so?', a question back, a change or silence: 'false'.",
)
def place_hold(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    use_calling_number: str,
    caller_confirmed: str,
):
    req = holds.request(conv)
    if req["ref"]:
        return (
            f"The hold is already placed ({req['ref']}); don't place it again. Ask if there's "
            "anything else."
        )
    req["wants_hold"] = True
    contact.take_name(req, name)
    misses = contact.take_phone(conv, req, phone_number, use_calling_number)
    holds.save(conv, req)
    if misses >= contact.MAX_UNCLEAR_PHONE:
        return required_handoff(
            conv,
            "HOLD_PHONE_NOT_CAPTURED",
            "Sorry, I'm having trouble getting your number. Let me put you through to the events "
            "team. One moment please.",
        )
    if misses:
        return f"{contact.unclear_line(misses, 'place_hold')}\n\n{holds.state(conv)}"
    if holds.missing(conv, req) or req["status"] != "open":
        return holds.next_or_question(conv, req)
    question = holds.question(conv, req)
    if not confirm.readback_is_current(
        conv, holds.READBACK_KEY, holds.fields(conv, req)
    ):
        return holds.next_or_question(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, holds.ON_YES)

    day = dates.iso(req["date"])
    expires = dates.today(conv) + timedelta(days=policy.hold_days(conv))
    try:
        ref = api_client.place_hold(
            conv,
            {
                "date": req["date"],
                "space": req["space"],
                "guests": req["guests"],
                "event_type": req["event_type"],
                "budget": req["budget"],
                "name": req["name"],
                "phone": req["phone"],
                "expires": expires.isoformat(),
            },
        )
    except Exception:
        conv.log.error("place_hold failed", exc_info=True)
        return required_handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't place that hold just now. Let me put you through to the events "
            "team. One moment please.",
        )
    req["ref"] = ref
    holds.save(conv, req)
    confirm.forget_readback(conv, holds.READBACK_KEY)
    conv.write_metric("HOLD_PLACED", req["event_type"])
    conv.exit_flow()
    return (
        "HELD: a tentative hold, not a booking. Say: \"I've put a tentative hold on "
        f"{dates.say_date(conv, day)} at {venue.label(conv, req['space'])} until "
        f"{dates.say_date(conv, expires)}. A hold isn't a booking: our events team confirms "
        "bookings.\" Then ask if there's anything else."
    )
