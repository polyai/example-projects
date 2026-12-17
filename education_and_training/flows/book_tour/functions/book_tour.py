from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, connectors_calendar, contact, school, tours
from functions.handoff import required_handoff as handoff


@func_description(
    "Book the tour or open-day place. Call it when the caller picks an offered time, and whenever they give or correct their name, number or (when a tool asks for it) email: it asks for what's missing, then gives you the question. Called again after a yes, it books exactly what the caller heard."
)
@func_parameter(
    "slot",
    "The time they picked, as the id find_tour_slots gave, e.g. '2026-11-05T14:00'. Empty if not picked or unchanged.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A phone number the caller gave THIS time, as digits, e.g. '2015550123'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "use_calling_number",
    "'true' if the caller said to use the number they're calling from. Otherwise 'false'.",
)
@func_parameter(
    "email",
    "Their email written out as an address ('sam.rivera@gmail.com'), only once a tool has asked for it. Interpret what they said: 'at' = @, 'dot' or 'period' = '.', 'dash' or 'hyphen' = '-', 'underscore' = '_', 'plus' = '+', 'double X' = 'xx'; spelled letters, NATO or 'A for Apple' = 'a' (the letter only); 'gmail dot com' = 'gmail.com', 'dot co dot uk' = '.co.uk'; ignore 'all one word' or 'all lowercase'. E.g. 'jay double oh seven at gmail dot com' = 'joo7@gmail.com'. 'none' if they have none or won't give one. Empty if not given.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
def book_tour(
    conv: Conversation,
    flow: Flow,
    slot: str,
    name: str,
    phone_number: str,
    use_calling_number: str,
    email: str,
    caller_confirmed: str,
):
    tour = tours.request(conv)
    if tour["ref"]:
        return (
            f"The visit is already booked ({tour['ref']}); don't book it again. Ask if there's "
            "anything else."
        )
    if str(slot or "").strip():
        picked = tours.match_slot(tour, slot)
        if not picked:
            tours.save(conv, tour)
            return (
                "That time wasn't offered on this call. Offer only the times find_tour_slots gave, "
                f"or call find_tour_slots for another day.\n\n{tours.state(conv)}"
            )
        tour["slot"] = picked
    contact.take_name(tour, name)
    misses = contact.take_phone(conv, tour, phone_number, use_calling_number)
    tours.save(conv, tour)
    if misses >= contact.MAX_UNCLEAR_PHONE:
        return handoff(
            conv,
            "TOUR_PHONE_NOT_CAPTURED",
            "Sorry, I'm having trouble getting your number. Let me put you through to the office. "
            "One moment, please.",
        )
    if misses:
        return f"{contact.unclear_line(misses, 'book_tour')}\n\n{tours.state(conv)}"
    email_retry = tours.take_email(tour, email) if tour["email_needed"] else ""
    tours.save(conv, tour)
    if tours.email_not_captured(tour):
        conv.write_metric(
            "TOUR_EMAIL_NOT_CAPTURED", "none" if tour["no_email"] else "unclear"
        )
        return handoff(
            conv,
            "TOUR_EMAIL_NOT_CAPTURED",
            "I need an email address to book the tour. Let me put you through to the office. One "
            "moment, please.",
        )
    if email_retry:
        return f"{email_retry}\n\n{tours.state(conv)}"
    if tours.missing(conv, tour):
        return tours.next_or_question(conv, tour)
    question = tours.question(conv, tour)
    if not confirm.readback_is_current(
        conv, tours.READBACK_KEY, tours.fields(conv, tour)
    ):
        return tours.next_or_question(conv, tour)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, tours.ON_YES)
    try:
        ref = api_client.book_visit(
            conv,
            {
                "visit": tour["visit"],
                "slot": tour["slot"],
                "name": tour["name"],
                "phone": tour["phone"],
                "email": tour["email"],
                "event_type_id": tours.type_id(tour),
            },
        )
    except connectors_calendar.CalendarError:
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't book that just now. Let me put you through to the office. One "
            "moment, please.",
        )
    except Exception:
        conv.log.error("book_tour failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't book that just now. Let me put you through to the office. One "
            "moment, please.",
        )
    tour["ref"] = ref
    tours.save(conv, tour)
    confirm.forget_readback(conv, tours.READBACK_KEY)
    conv.write_metric("VISIT_BOOKED", tour["visit"])
    conv.exit_flow()
    minutes = (
        school.OPEN_DAY_MINUTES if tour["visit"] == "open_day" else school.TOUR_MINUTES
    )
    what = "your place at the open day" if tour["visit"] == "open_day" else "your tour"
    return (
        f'BOOKED: {what} is booked. Say: "Done, {what} is booked for '
        f'{tours.say_slot(conv, tour["slot"])}. It takes {tours.say_length(minutes)}." Then ask '
        "if there's anything else."
    )
