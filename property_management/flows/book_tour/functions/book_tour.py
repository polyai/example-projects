from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, contact, tours
from functions.handoff import required_handoff as handoff


@func_description(
    "Book the tour. Call it when the caller picks one of the offered times, and whenever they give or correct their name or number: it asks for what's missing, then gives you the yes-or-no question. Called again once the caller agrees, it books exactly what the caller heard."
)
@func_parameter(
    "slot",
    "The time they picked, as the id find_tour_slots gave, e.g. '2026-11-05T14:00'. Empty if not picked or unchanged.",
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
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'sounds good', 'go on'), is agreement. 'Hmm', 'I think so?', a question back, a change or silence: 'false'.",
)
def book_tour(
    conv: Conversation,
    flow: Flow,
    slot: str,
    name: str,
    phone_number: str,
    use_calling_number: str,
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
            "Sorry, I'm having trouble getting your number. Let me put you through to the leasing "
            "team. One moment please.",
        )
    if misses:
        return f"{contact.unclear_line(misses, 'book_tour')}\n\n{tours.state(conv)}"
    if tours.missing(conv, tour):
        return tours.next_or_question(conv, tour)
    question = tours.question(conv, tour)
    if not confirm.readback_is_current(
        conv, tours.READBACK_KEY, tours.fields(conv, tour)
    ):
        return tours.next_or_question(conv, tour)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, tours.ON_YES)
    prospect = conv.state.prospect if isinstance(conv.state.prospect, dict) else {}
    try:
        ref = api_client.book_tour(
            conv,
            {
                "slot": tour["slot"],
                "name": tour["name"],
                "phone": tour["phone"],
                "floor_plan": prospect.get("floor_plan", ""),
                "move_in": prospect.get("move_in", ""),
            },
        )
    except Exception:
        conv.log.error("book_tour failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't book that tour just now. Let me put you through to the leasing "
            "team. One moment please.",
        )
    tour["ref"] = ref
    tours.save(conv, tour)
    confirm.forget_readback(conv, tours.READBACK_KEY)
    conv.write_metric("TOUR_BOOKED", tour["slot"][:10])
    conv.exit_flow()
    to_see = f", to see {tours.plan(conv)}" if tours.plan(conv) else ""
    return (
        f'BOOKED: the tour is in the diary. Say: "Done, your tour is booked for '
        f"{tours.say_slot(conv, tour['slot'])}{to_see}.\" Then ask if there's anything else."
    )
