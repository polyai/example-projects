from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, quotes


@func_description(
    "Book the licensed agent's callback the caller heard in the booking question, once they've agreed to it."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. A yes, or an acknowledgement in answer to it ('okay', 'sure', 'go ahead'), is agreement. A correction, a question or silence is not: 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Booking that now.", 3), ("Nearly done.", 3)],
)
def book_callback(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = quotes.request(conv)
    if req["booked"] and not req["offer"]:
        return "The callback is already booked; don't book it again. Ask if there's anything else."
    if quotes.missing(conv, req) or quotes.blocked(conv, req) or not req["offer"]:
        return quotes.offer_next(conv, req)
    if req["consent"] is False:
        return quotes.offer_next(conv, req)

    fields = quotes.fields(conv, req)
    question = quotes.question(conv, req)
    if not confirm.readback_is_current(conv, quotes.READBACK_KEY, fields):
        return quotes.offer_next(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask(question, quotes.ON_YES)

    when = quotes.offer_time(req)
    summary = quotes.summary(conv, req)
    try:
        booked_id = api_client.book_callback(
            conv,
            {
                "agency_time": when.strftime("%Y-%m-%d %H:%M"),
                "name": req["name"],
                "phone": req["phone"],
                "line": req["line"],
            },
        )
        api_client.save_lead(
            conv,
            {
                "kind": "callback",
                "callback_id": booked_id,
                "callback_at": when.isoformat(),
                "line": req["line"],
                "name": req["name"],
                "phone": req["phone"],
                "consent_to_contact": bool(req["consent"]),
                "summary": summary,
            },
        )
    except Exception:
        conv.log.error("book_callback failed", exc_info=True)
        return (
            "The callback couldn't be booked. Say sorry, and offer to take a message for our "
            "licensed agents instead (start_message, topic 'quote_follow_up')."
        )
    req["booked"] = {"id": booked_id, "when": when.isoformat()}
    req["offer"] = None
    quotes.save(conv, req)
    confirm.forget_readback(conv, quotes.READBACK_KEY)
    conv.write_metric("QUOTE_CALLBACK_BOOKED", req["line"])
    line = (
        f"That's booked. A licensed agent will call you {quotes.say_slot(conv, when)} about your "
        f"{quotes.label(req)}."
    )
    conv.exit_flow()
    return (
        f'BOOKED: the callback. Say: "{line}" Then ask if there\'s anything else. Never give a '
        "price or say they're eligible or covered."
    )
