from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, visits
from functions.handoff import transfer


@func_description(
    "Book the site visit offered, once the caller has said yes to the yes-or-no question. Books exactly what the caller heard; if anything changed since, it asks again first. A new booking on this call replaces the earlier one."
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
def book_site_visit(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = visits.request(conv)
    if req["booked"] and not req["offer"]:
        return "This visit is already booked; don't book it again. Ask if there's anything else."
    if visits.fit_failure(conv, req) or visits.missing(req) or not req["offer"]:
        result = visits.offer_next(conv, req)
        return f"NOT BOOKED. {result}" if isinstance(result, str) else result
    q = visits.question(conv, req)
    if not confirm.readback_is_current(
        conv, visits.READBACK_KEY, visits.fields(conv, req)
    ):
        return visits.offer_next(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, visits.ON_YES, "book_site_visit")

    replaces = req["booked"]["ref"] if req["booked"] else ""
    offer = req["offer"]
    try:
        ref = api_client.create_site_visit(
            conv,
            {
                "project_type": req["project_type"],
                "scope": req["scope"],
                "zip": req["zip"],
                "budget_max": req["budget"],
                "start": req["start"],
                "name": req["name"],
                "address": req["address"],
                "phone": req["phone"],
                "date": offer["date"],
                "time": offer["time"],
            },
            replaces=replaces,
        )
    except Exception:
        conv.log.error("create_site_visit failed", exc_info=True)
        return transfer(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "office, one moment please.",
        )
    req["booked"] = {"ref": ref, "date": offer["date"], "time": offer["time"]}
    req["offer"] = None
    visits.save(conv, req)
    confirm.forget_readback(conv, visits.READBACK_KEY)
    conv.write_metric("SITE_VISIT_BOOKED", req["project_type"])
    conv.exit_flow()
    swap = (
        ", and it replaces your earlier booking" if replaces and replaces != ref else ""
    )
    fee = visits.fee_line(conv)
    return (
        f"BOOKED: Say: \"You're all set: your site visit is booked for "
        f"{visits.say_slot(conv, offer)}{swap}. {fee + ' ' if fee else ''}Your reference is "
        f"{visits.say_reference(ref)}.\" Then ask if there's anything else; if they need nothing "
        "else, call end_call. Don't repeat the details."
    )
