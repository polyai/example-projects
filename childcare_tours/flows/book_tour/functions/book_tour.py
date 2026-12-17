from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    center,
    confirm,
    connectors_calendar,
    contact,
    places,
    tours,
)
from functions.handoff import required_handoff as handoff


@func_description(
    "Book the tour. Call it when the caller picks an offered time, and whenever they give or correct their name, number or (when a tool asks for it) email: it asks for what's missing, then gives you the question. Called again after a yes, it books exactly what the caller heard."
)
@func_parameter(
    "slot",
    "The time they picked, as the id find_tour_slots gave, e.g. '2026-11-05T15:30'. Empty if not picked or unchanged.",
)
@func_parameter("name", "The parent's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A phone number the caller gave THIS time, as digits, e.g. '6145550142'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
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
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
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
            f"The tour is already booked ({tour['ref']}); don't book it again. Ask if there's "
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
            "Sorry, I'm having trouble getting your number. Let me put you through to the front "
            "desk. One moment please.",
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
            "I need an email address to book the tour. Let me put you through to the front "
            "desk. One moment please.",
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
    place = places.request(conv)
    try:
        ref = api_client.book_tour(
            conv,
            {
                "slot": tour["slot"],
                "room": place["room"],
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
            "I'm sorry, I couldn't book that tour just now. Let me put you through to the front "
            "desk. One moment please.",
        )
    except Exception:
        conv.log.error("book_tour failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't book that tour just now. Let me put you through to the front "
            "desk. One moment please.",
        )
    tour["ref"] = ref
    tours.save(conv, tour)
    confirm.forget_readback(conv, tours.READBACK_KEY)
    conv.write_metric("TOUR_BOOKED", tour["slot"][:10])
    conv.exit_flow()
    done = (
        f"Done, your tour is booked for {tours.say_slot(conv, tour['slot'])}. It takes about "
        f"{center.TOUR_MINUTES} minutes."
    )
    if place["status"] == "none" and not place["ref"]:
        return (
            f'BOOKED. Say: "{done} Would you like to join the waitlist as well?" Then wait for '
            "the answer; if they want to, call start_place_inquiry with asked_for_waitlist='true'."
        )
    return f'BOOKED. Say: "{done}" Then ask if there\'s anything else.'
