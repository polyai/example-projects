from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, connectors_calendar, consults, sms_capability
from functions.handoff import cant_finish


@func_description(
    "Book the consultation time the caller heard in the booking question, once they've said yes. Books exactly what the caller heard; if anything changed since, it asks again first. A new booking on this call replaces the earlier one."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, booking that in now.", 3), ("Just a moment.", 3)],
)
def book_consultation(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = consults.request(conv)
    if req["booked"] and not req["chosen"]:
        return (
            "This is already booked; don't book it again. Ask if there's anything else."
        )
    if consults.missing(req) or not req["chosen"]:
        return f"NOT BOOKED. {consults.next_step(conv, req)}"
    q = consults.question(conv, req)
    if not confirm.readback_is_current(conv, consults.KEY, consults.fields(conv, req)):
        return consults.next_step(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, consults.ON_YES)

    replaces = {**req["booked"], "ref": req["booked_ref"]} if req["booked"] else None
    chosen = req["chosen"]
    try:
        booking = api_client.create_consultation(
            conv,
            {
                **chosen,
                "start": consults.start_of(chosen["index"]),
                "area": req["area"],
                "matter": req["matter"],
                "other_party": req["other_party"],
                "format": req["format"],
                "name": req["name"],
                "phone": req["phone"],
                "email": req["email"],
                "event_type_id": consults.type_id(req),
            },
            replaces=replaces,
        )
    except connectors_calendar.CalendarError:
        return cant_finish(
            conv, "API_ERROR", "I couldn't complete that booking just now"
        )
    except Exception:
        conv.log.error("create_consultation failed", exc_info=True)
        return cant_finish(
            conv, "API_ERROR", "I couldn't complete that booking just now"
        )
    ref = booking["ref"]
    req["booked"] = {**chosen, "calendar_uid": booking["calendar_uid"]}
    req["booked_ref"], req["chosen"], req["rejected"] = ref, None, []
    req["text"] = ""
    consults.save(conv, req)
    confirm.forget_readback(conv, consults.KEY)
    conv.write_metric("CONSULT_BOOKED", req["area"])
    swap = ", in place of the earlier one" if replaces else ""
    declined = (
        " The other party's name was declined, so the firm will finish the conflict check first."
        if req["other_party"] == "declined"
        else ""
    )
    done = (
        f"You're all set: your {req['area']} consultation is booked for "
        f"{consults.say_slot(conv, req['booked'])}, {consults.FORMAT_WORDS[req['format']]}"
        f"{swap}.{declined}"
    )
    if not sms_capability.ready(conv, consults.SMS_TEMPLATE):
        # Texting is off: no text offer, and the task is done.
        req["text"] = "unavailable"
        consults.save(conv, req)
        conv.exit_flow()
        return (
            f'BOOKED: the consultation is in the diary. Say: "{done}" Then ask if there\'s '
            "anything else. Never offer a text."
        )
    # The text offer, used up by the send: send_consultation_text sends nothing without it.
    req["text_offered"] = True
    consults.save(conv, req)
    return (
        f'BOOKED: the consultation is in the diary. Say: "{done}" Then ask: '
        f'"{consults.text_question(req)}" and wait for the answer; call send_consultation_text '
        "with it. Never pass 'true' before the caller has answered it."
    )
