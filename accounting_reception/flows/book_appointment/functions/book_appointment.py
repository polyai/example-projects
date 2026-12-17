from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, confirm, connectors_calendar
from functions.handoff import cant_finish


@func_description(
    "Book the meeting the caller heard in the booking question, once they've said yes. Books exactly what the caller heard; if anything changed since, it asks again first. A new booking on this call replaces the earlier one."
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
def book_appointment(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = appointments.request(conv)
    if req["booked"] and not req["chosen"]:
        return (
            "This is already booked; don't book it again. Ask if there's anything else."
        )
    if appointments.missing(req):
        return appointments.next_step(conv, req)
    q = appointments.question(conv, req)
    if not confirm.readback_is_current(
        conv, appointments.KEY, appointments.fields(conv, req)
    ):
        return appointments.next_step(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(conv, q, appointments.ON_YES)

    replaces = {**req["booked"], "ref": req["booked_ref"]} if req["booked"] else None
    chosen = req["chosen"]
    try:
        booking = api_client.create_appointment(
            conv,
            {
                **chosen,
                "slot": appointments.slot_id(chosen),
                "service": req["service"],
                "client_status": req["client_status"],
                "format": req["format"],
                "name": req["name"],
                "phone": req["phone"],
                "email": req["email"],
                "event_type_id": appointments.type_id(req),
            },
            replaces=replaces,
        )
    except connectors_calendar.CalendarError:
        return cant_finish(
            conv, "API_ERROR", "I couldn't complete that booking just now"
        )
    except Exception:
        conv.log.error("create_appointment failed", exc_info=True)
        return cant_finish(
            conv, "API_ERROR", "I couldn't complete that booking just now"
        )
    ref = booking["ref"]
    req["booked"] = {**chosen, "calendar_uid": booking["calendar_uid"]}
    req["booked_ref"], req["chosen"], req["offered"] = ref, None, []
    appointments.save(conv, req)
    confirm.forget_readback(conv, appointments.KEY)
    conv.write_metric("APPOINTMENT_BOOKED", req["service"])
    conv.exit_flow()
    swap = ", in place of the earlier one" if replaces else ""
    done = (
        f"You're all set: your {appointments.label(req)} is booked for "
        f"{appointments.say_slot(conv, req['booked'])}, "
        f"{appointments.FORMAT_WORDS[req['format']]}{swap}. Would you like the document "
        "checklist by email?"
    )
    given = (
        f" ({req['email']}, the one they gave for the booking)" if req["email"] else ""
    )
    return (
        f'BOOKED: the meeting is in the diary. Say: "{done}" Then, if they want the checklist, '
        f"call start_checklist with checklist='{appointments.checklist_for(req)}' and their "
        f"email address{given}. Don't repeat the details."
    )
