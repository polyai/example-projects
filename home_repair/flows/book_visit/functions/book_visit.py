from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, connectors_calendar, visits
from functions.handoff import transfer


@func_description(
    "Book the arrival window offered, once the caller has said yes to the yes-or-no question. Books exactly what the caller heard; if anything changed since, it asks again first. A new booking on this call replaces the earlier one."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'sounds good', 'go on'), is agreement. 'Hmm', 'I think so?', a question back, a change or silence: 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("Okay, booking that in for you now.", 3),
        ("Just a moment.", 3),
        ("Nearly there.", 3),
    ],
)
def book_visit(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = visits.request(conv)
    if req["booked"] and not req["offer"]:
        return "This visit is already booked; don't book it again. Ask if there's anything else."
    if req["zip_ok"] is False or visits.missing(req) or not req["offer"]:
        result = visits.offer_next(conv, req)
        return f"NOT BOOKED. {result}" if not req.get("diary_down") else result
    q = visits.question(conv, req)
    if not confirm.readback_is_current(
        conv, visits.READBACK_KEY, visits.fields(conv, req)
    ):
        return visits.offer_next(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, visits.ON_YES)

    replaces = req["booked"] or {}
    offer = req["offer"]
    try:
        booked = api_client.create_booking(
            conv,
            {
                "type": "estimate" if visits.is_estimate(req) else "repair",
                "trade": req["trade"],
                "need": req["need"],
                "problem": req["problem"],
                "urgency": visits.urgency(req),
                "name": req["name"],
                "address": req["address"],
                "zip": req["zip"],
                "phone": req["phone"],
                "email": req["email"],
                "event_type_id": visits.visit_type_id(req),
                "date": offer["date"],
                "start": offer["start"],
            },
            replaces=replaces,
        )
    except connectors_calendar.CalendarError as error:
        # Logged and counted by reason (email_required: the event type asks for an email this
        # call doesn't collect). Nothing was booked.
        conv.log.error(
            "create_booking failed", operation=error.operation, reason=error.reason
        )
        return transfer(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "office, one moment please.",
        )
    except Exception:
        conv.log.error("create_booking failed", exc_info=True)
        return transfer(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "office, one moment please.",
        )
    ref = booked["ref"]
    req["booked"] = {
        "ref": ref,
        "calendar_uid": booked["calendar_uid"],
        "date": offer["date"],
        "start": offer["start"],
    }
    req["offer"] = None
    visits.save(conv, req)
    confirm.forget_readback(conv, visits.READBACK_KEY)
    conv.write_metric("VISIT_BOOKED", req["trade"] or "unknown")
    conv.exit_flow()
    # The question just named the day and window; the done line doesn't repeat them.
    what = visits.visit_words(req).split(" ", 1)[1]
    fee = visits.fee_line(conv, req)
    fee = f"{fee} " if fee else ""
    swap = ", and it replaces your earlier booking" if replaces.get("ref") else ""
    return (
        f"BOOKED: the {what}. Say: \"You're all set: your {what} is "
        f"booked{swap}. {fee}Your reference is {visits.say_reference(ref)}.\" Then ask if there's "
        "anything else. Don't repeat the details. If they then want a different day, time or "
        "window (even later the same day), call start_booking."
    )
