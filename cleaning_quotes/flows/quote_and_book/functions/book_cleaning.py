from _gen import *  # <AUTO GENERATED>
from functions import api_client, cleans, confirm
from functions.handoff import transfer


@func_description(
    "Book the crew arrival window offered, once the caller has said yes to the yes-or-no question. Books exactly what the caller heard; if anything changed since, it asks again first. A new booking on this call replaces the earlier one."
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
def book_cleaning(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = cleans.request(conv)
    if req["booked"] and not req["offer"]:
        return "This clean is already booked; don't book it again. Ask if there's anything else."
    if (
        req["zip_ok"] is False
        or cleans.rule_stop(conv, req)
        or cleans.missing(conv, req)
        or not req["offer"]
    ):
        return f"NOT BOOKED. {cleans.offer_next(conv, req)}"
    q = cleans.question(conv, req)
    if not confirm.readback_is_current(
        conv, cleans.READBACK_KEY, cleans.fields(conv, req)
    ):
        return cleans.offer_next(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, cleans.ON_YES)

    replaces = req["booked"]["ref"] if req["booked"] else ""
    offer = req["offer"]
    price = cleans.quote(conv, req) or {}
    try:
        ref = api_client.create_booking(
            conv,
            {
                "clean_type": req["clean_type"],
                "bedrooms": req["bedrooms"],
                "full_baths": req["full_baths"],
                "half_baths": req["half_baths"],
                "frequency": req["frequency"],
                "add_ons": req["add_ons"],
                "price": price.get("price"),
                "plan_price": price.get("plan_price"),
                "name": req["name"],
                "address": req["address"],
                "zip": req["zip"],
                "phone": req["phone"],
                "pets": req["pets"],
                "access": req["access"],
                "date": offer["date"],
                "start": offer["start"],
            },
            replaces=replaces,
        )
    except Exception:
        conv.log.error("create_booking failed", exc_info=True)
        return transfer(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "office, one moment please.",
        )
    req["booked"] = {"ref": ref, "date": offer["date"], "start": offer["start"]}
    req["offer"] = None
    cleans.save(conv, req)
    confirm.forget_readback(conv, cleans.READBACK_KEY)
    conv.write_metric("CLEAN_BOOKED", req["clean_type"])
    conv.exit_flow()
    # The question just named the day and window; the done line doesn't repeat them.
    what = (
        "first clean"
        if cleans.is_plan(req)
        else cleans.CLEAN_WORDS[req["clean_type"]][2:]
    )
    swap = (
        ", and it replaces your earlier booking" if replaces and replaces != ref else ""
    )
    link = (
        " We'll text you a secure link to add your card and any access code."
        if req["clean_type"] != "walkthrough"
        else ""
    )
    price_line = cleans.booked_price(conv, req)
    price_line = f"{price_line} " if price_line else ""
    done = (
        f"You're all set: your {what} is booked{swap}. {price_line}Your reference is "
        f"{cleans.say_reference(ref)}.{link}"
    )
    return f"BOOKED. Say: \"{done}\" Then ask if there's anything else; don't repeat the details."
