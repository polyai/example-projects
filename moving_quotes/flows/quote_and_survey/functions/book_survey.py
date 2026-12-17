from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, moves
from functions.handoff import transfer


@func_description(
    "Book the survey slot offered, once the caller has said yes to the yes-or-no question. Books exactly what the caller heard; if anything changed since, it asks again first. A new booking on this call replaces the earlier one."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'sounds good', 'go on'), is agreement. 'Hmm', 'I think so?', a question back, a change or silence: 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, booking that in for you now.", 3), ("Just a moment.", 3)],
)
def book_survey(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = moves.request(conv)
    if req["booked"] and not req["offer"]:
        return "This survey is already booked; don't book it again. Ask if there's anything else."
    if moves.missing(req) or not req["offer"]:
        return f"NOT BOOKED. {moves.offer_next(conv, req)}"
    q = moves.question(conv, req)
    if not confirm.readback_is_current(
        conv, moves.READBACK_KEY, moves.fields(conv, req)
    ):
        return moves.offer_next(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, moves.ON_YES)

    replaces = req["booked"]
    offer = req["offer"]
    est = moves.estimate(conv, req) or {}
    try:
        api_client.create_survey(
            conv,
            {
                "survey_type": offer["kind"],
                "date": offer["date"],
                "start": offer["start"],
                "minutes": moves.SURVEYS[offer["kind"]]["minutes"],
                "name": req["name"],
                "phone": req["phone"],
                "address": req["address"],
                "from_city": req["from_city"],
                "to_city": req["to_city"],
                "move_date": req["move_date"],
                "home_size": req["home_size"],
                "flights_from": req["flights_from"],
                "flights_to": req["flights_to"],
                "items": req["items"],
                "range_low": est.get("low"),
                "range_high": est.get("high"),
            },
            replaces=replaces,
        )
    except Exception:
        conv.log.error("create_survey failed", exc_info=True)
        return transfer(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "office, one moment please.",
        )
    req["booked"] = dict(offer)
    req["offer"] = None
    moves.save(conv, req)
    confirm.forget_readback(conv, moves.READBACK_KEY)
    conv.write_metric("SURVEY_BOOKED", offer["kind"])
    conv.exit_flow()
    # The question just named the day and time; the done line doesn't repeat them.
    words = moves.SURVEYS[offer["kind"]]["words"].split(" ", 1)[1]
    swap = ", and it replaces your earlier one" if replaces else ""
    how = (
        "The estimator will come to the home."
        if offer["kind"] == "in_home"
        else "The estimator will video call you on that number."
    )
    done = f"You're all set: your {words} is booked{swap}. {how}"
    return f"BOOKED. Say: \"{done}\" Then ask if there's anything else; don't repeat the details."
