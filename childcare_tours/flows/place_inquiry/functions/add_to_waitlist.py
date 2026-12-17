from _gen import *  # <AUTO GENERATED>
from functions import api_client, center, confirm, contact, dates, places
from functions.handoff import required_handoff as handoff


@func_description(
    "The waitlist. Call it as soon as the caller asks to join the waitlist, and whenever they give or correct their name, number or the child's first name: it asks for what's missing, then gives you the question. Called again after a yes, it adds exactly what the caller heard."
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
    "child_first_name",
    "The child's first name as the caller said it. Empty if not given or not named yet.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def add_to_waitlist(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    use_calling_number: str,
    child_first_name: str,
    caller_confirmed: str,
):
    req = places.request(conv)
    if req["ref"]:
        return (
            f"This family is already on the waitlist ({req['ref']}); don't add them again. Ask if "
            "there's anything else."
        )
    req["wants_waitlist"] = True
    contact.take_name(req, name)
    child = " ".join(str(child_first_name or "").split())
    if not dates.blank(child) and child.lower() not in ("none", "no name", "not named"):
        req["child"] = child[:1].upper() + child[1:]
    misses = contact.take_phone(conv, req, phone_number, use_calling_number)
    places.save(conv, req)
    if misses >= contact.MAX_UNCLEAR_PHONE:
        return handoff(
            conv,
            "WAITLIST_PHONE_NOT_CAPTURED",
            "Sorry, I'm having trouble getting your number. Let me put you through to the front "
            "desk. One moment please.",
        )
    if misses:
        return (
            f"{contact.unclear_line(misses, 'add_to_waitlist')}\n\n{places.state(conv)}"
        )
    if req["status"] == "open":
        return (
            "There's a place open, so no waitlist is needed: say so, and offer a tour (call "
            f"start_tour if they'd like one).\n\n{places.state(conv)}"
        )
    gap = places.missing(conv, req)
    if gap.startswith("the child's first name"):
        req["child_asked"] = True
        places.save(conv, req)
        return (
            "Ask for the child's first name; if there isn't one yet, that's fine. Then call "
            f"add_to_waitlist again with it, or empty.\n\n{places.state(conv)}"
        )
    if gap or req["status"] != "none":
        return places.next_or_question(conv, req)
    question = places.question(conv, req)
    if not confirm.readback_is_current(
        conv, places.READBACK_KEY, places.fields(conv, req)
    ):
        return places.next_or_question(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, places.ON_YES)
    try:
        ref = api_client.add_to_waitlist(
            conv,
            {
                "room": req["room"],
                "schedule": req["schedule"],
                "start": req["start"],
                "birth": req["birth"],
                "child": req["child"],
                "name": req["name"],
                "phone": req["phone"],
            },
        )
    except Exception:
        conv.log.error("add_to_waitlist failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't add you to the waitlist just now. Let me put you through to "
            "the front desk. One moment please.",
        )
    req["ref"] = ref
    places.save(conv, req)
    confirm.forget_readback(conv, places.READBACK_KEY)
    conv.write_metric("WAITLIST_ADDED", req["room"])
    conv.exit_flow()
    start = center.month(req["start"])
    done = (
        f"Done, {places.who(conv, req)} is on the {center.SCHEDULES[req['schedule']]} "
        f"{center.label(req['room'])} waitlist for {center.say_month(start)}. I can't promise "
        "a place or a date. Would you like to book a tour as well?"
    )
    return (
        f'ADDED TO THE WAITLIST. Say: "{done}" Then wait for the answer; if they want a tour, '
        "call start_tour."
    )
