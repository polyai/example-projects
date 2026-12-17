from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, consults


@func_description(
    "The caller wants to book a consultation (a first meeting with an attorney). Call it as soon as that's clear, with what they've said. Not for a legal question on its own."
)
@func_parameter(
    "practice_area",
    "Exactly one of: 'immigration' (visas, green cards, citizenship, DACA, asylum, deportation), 'family' (divorce, custody, child support, adoption, a protective order), 'employment' (firing, discrimination, harassment, wages, severance), or 'other' for any matter outside those (criminal, DWI, personal injury, bankruptcy, real estate, wills). Empty if not clear yet.",
)
@func_parameter(
    "matter",
    "What it's about in a few words from the caller ('green card for spouse', 'divorce'). Empty if not said.",
)
@func_parameter(
    "other_party_name",
    "Family or employment only: the spouse, other parent or employer, if the caller already named them ('Lakeside Logistics'). Empty if not named.",
)
@func_parameter(
    "date",
    "The day they asked for as YYYY-MM-DD, worked out with the date guide ('Friday', 'November 3rd', 'tomorrow'). Empty if not said; never ask for a day.",
)
@func_parameter(
    "time_of_day",
    "'morning', 'afternoon' or 'any' (any time, either, they don't mind). Empty if not said or they named a time.",
)
@func_parameter(
    "exact_time",
    "A time they named, as HH:MM 24-hour ('2:30pm' is '14:30'; if they didn't say am or pm and it isn't clear, ask). Empty if not said.",
)
def start_consultation(
    conv: Conversation,
    practice_area: str,
    matter: str,
    other_party_name: str,
    date: str,
    time_of_day: str,
    exact_time: str,
):
    conv.write_metric("PRIMARY_INTENT", "CONSULTATION")
    off = connector_flows.gate(conv, "book_consultation")
    if off:
        return off
    req = consults.request(conv)
    area = consults.norm_area(practice_area)
    if area is None:
        return f"{consults.AREA_CHOICES}. Choose from what the caller said, then call again."
    if area == "other":
        if conv.current_flow == "book_consultation":
            conv.exit_flow()
        return (
            f'NOT HANDLED: say plainly, in these words: "{consults.REFERRAL}" Give no phone number '
            "or web address for it, offer no consultation or times, and book nothing. Then ask if "
            "there's anything else."
        )
    if conv.current_flow == "book_consultation" and not req["booked"]:
        if area and area != req["area"]:
            req["area"] = area
            consults.save(conv, req)
        return (
            "You're already booking this consultation; carry on with the flow's tools."
        )
    if req["booked"]:
        conv.goto_flow("book_consultation")
        return (
            f"They already have a consultation booked for {consults.say_slot(conv, req['booked'])}. "
            "If they want a different day or time, call find_consultation_slots with it; the new "
            f"booking replaces the old one.\n\n{consults.state(conv, req)}"
        )
    req = consults.new_request()
    confirm.forget_readback(conv, consults.KEY)
    req["area"] = area
    req["matter"] = consults.clean(matter)
    other = consults.clean(other_party_name)
    if other and area in consults.AREAS and consults.AREAS[area]["other_party"]:
        req["other_party"] = other
    consults.take_phone(conv, req, "")
    retry = consults.take_when(conv, req, date, time_of_day, exact_time)
    conv.goto_flow("book_consultation")
    if retry:
        consults.save(conv, req)
        return (
            f"{retry} Pass the day or time to find_consultation_slots.\n\n"
            f"{consults.state(conv, req)}"
        )
    if not area:
        consults.save(conv, req)
        return (
            "Ask in one short question what the consultation is about. Then call "
            f"update_consultation with it.\n\n{consults.state(conv, req)}"
        )
    return consults.next_step(conv, req)
