from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, leads
from functions.handoff import required_handoff

DONE = {
    "showing": "One of our agents will meet you at the home.",
    "buyer_call": "One of our buyer's agents will call you then.",
}


@func_description(
    "Book the showing or buyer call offered, once the caller has said yes to the yes-or-no question. Books exactly what the caller heard; if anything changed since, it asks again first. A new booking on this call replaces the earlier one."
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
def book_buyer_appointment(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = leads.request(conv, "buyer")
    if leads.already_booked(req):
        return (
            "This is already booked; don't book it again. Ask if there's anything else."
        )
    stop = leads.blocked(req, conv)
    if stop:
        return stop
    if leads.missing(req) or not req["offer"]:
        return f"NOT BOOKED. {leads.offer_next(conv, req)}"
    q = leads.question(conv, req)
    if not confirm.readback_is_current(conv, "buyer", leads.fields(conv, req)):
        return leads.offer_next(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, leads.ON_YES["buyer"])

    replaces = req["booked"]
    offer = req["offer"]
    listing = req["listing"] if offer["kind"] == "showing" else None
    try:
        booked_id = api_client.create_appointment(
            conv,
            {
                "kind": offer["kind"],
                "date": offer["date"],
                "start": offer["start"],
                "listing_id": listing["id"] if listing else "",
                "listing_address": listing["street"] if listing else "",
                "name": req["name"],
                "phone": req["phone"],
                "financing": req["financing"],
                "timeline": req["timeline"],
                "has_agent": bool(req["has_agent"]),
                "tier": leads.tier(req),
                "notes": "",
            },
            replaces=replaces,
        )
    except Exception:
        conv.log.error("create_appointment failed", exc_info=True)
        return required_handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't complete that booking just now. Let me put you through to the "
            "office, one moment please.",
        )
    req["booked"] = {**offer, "listing_id": listing["id"] if listing else ""}
    req["booked_id"] = booked_id
    req["offer"] = None
    leads.save(conv, req)
    confirm.forget_readback(conv, "buyer")
    conv.write_metric("APPOINTMENT_BOOKED", offer["kind"])
    conv.exit_flow()
    # The question just named the day and time; the done line doesn't repeat them.
    words = leads.APPOINTMENTS[offer["kind"]]["words"].split(" ", 1)[1]
    swap = ", and it replaces your earlier one" if replaces else ""
    note = " (replacing the earlier one)" if replaces else ""
    return (
        f"BOOKED: the {words}{note}. Say: \"You're all set: your {words} is booked{swap}. "
        f"{DONE[offer['kind']]}\" Then ask if there's anything else. Don't repeat the details, "
        "and never mention any rating."
    )
