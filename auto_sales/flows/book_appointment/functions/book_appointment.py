from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, confirm, contact, dates
from functions.handoff import required_handoff


@func_description(
    "Book the test drive or appraisal. Call it when the caller picks one of the offered times, and whenever they give or correct their name or number: it asks for what's missing, then gives you the yes-or-no question. Called again after a clear yes, it books exactly what the caller heard."
)
@func_parameter(
    "slot_date",
    "The date of the time they picked, YYYY-MM-DD, as offered. Empty if none.",
)
@func_parameter(
    "slot_time", "The time they picked, 24-hour HH:MM, as offered. Empty if none."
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
    "'true' only if the caller's latest reply agreed to the question this tool last gave: a yes, or 'Okay', 'sure' or 'go ahead' in answer to it, is agreement. A no, a change, a question or anything unclear: 'false'.",
)
def book_appointment(
    conv: Conversation,
    flow: Flow,
    slot_date: str,
    slot_time: str,
    name: str,
    phone_number: str,
    use_calling_number: str,
    caller_confirmed: str,
):
    appt = appointments.request(conv)
    if appt["ref"]:
        return f"It's already booked ({appt['ref']}); don't book it again. Ask if there's anything else."
    if not appt["kind"]:
        return "Call start_appointment first, with the kind of visit and the car."
    if not dates.blank(slot_date) and dates.iso(slot_date) is None:
        return dates.NOT_A_DATE
    if not dates.blank(slot_time) and dates.hhmm(slot_time) is None:
        return dates.NOT_A_TIME
    if str(slot_date or "").strip() or str(slot_time or "").strip():
        picked = appointments.match_slot(appt, slot_date, slot_time)
        if not picked:
            appointments.save(conv, appt)
            return (
                "That time wasn't offered on this call. Offer only the times "
                "find_appointment_slots gave, or call find_appointment_slots for another day."
                f"\n\n{appointments.state(conv)}"
            )
        appt["slot"] = picked
    contact.take_name(appt, name)
    misses = contact.take_phone(conv, appt, phone_number, use_calling_number)
    appointments.save(conv, appt)
    if misses >= contact.MAX_UNCLEAR_PHONE:
        return required_handoff(
            conv,
            "APPOINTMENT_PHONE_NOT_CAPTURED",
            "Sorry, I'm having trouble getting your number. Let me put you through to the sales "
            "team. One moment please.",
        )
    if misses:
        return f"{contact.unclear_line(misses, 'book_appointment')}\n\n{appointments.state(conv)}"
    if appointments.missing(conv, appt):
        return appointments.next_or_question(conv, appt)
    question = appointments.question(conv, appt)
    fields = appointments.fields(conv, appt)
    if not confirm.readback_is_current(conv, appointments.READBACK_KEY, fields):
        return appointments.next_or_question(conv, appt)
    if not confirm.is_true(caller_confirmed):
        return confirm.not_agreed(question, appointments.ON_YES)
    if not api_client.slot_free(conv, appt["slot"]):
        appt["slot"] = ""
        appointments.save(conv, appt)
        return (
            "That time has just been taken. Say so, then call find_appointment_slots for the same "
            f"day.\n\n{appointments.state(conv)}"
        )
    try:
        ref = api_client.book_appointment(
            conv,
            {
                "type": appt["kind"],
                "stock": appt["stock"],
                "trade_in": appt["trade_in"],
                "slot": appt["slot"],
                "name": appt["name"],
                "phone": appt["phone"],
            },
        )
    except Exception:
        conv.log.error("book_appointment failed")
        return required_handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't book that just now. Let me put you through to the sales team. "
            "One moment please.",
        )
    appt["ref"] = ref
    appointments.save(conv, appt)
    confirm.forget_readback(conv, appointments.READBACK_KEY)
    conv.write_metric("APPOINTMENT_BOOKED", appt["kind"])
    conv.exit_flow()
    return (
        f"BOOKED: the {appt['kind'].replace('_', ' ')} is booked. Say: "
        f'"{appointments.done_line(conv, appt)}" Then ask if there\'s anything else.'
    )
