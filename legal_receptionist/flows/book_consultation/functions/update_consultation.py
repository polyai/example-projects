from _gen import *  # <AUTO GENERATED>
from functions import consults
from functions.handoff import cant_finish


@func_description(
    "Save what the caller tells you for the consultation: the practice area and matter, the other party's name for the conflict check, how they'd like to meet, their name and the best number to reach them. Call it whenever the caller gives or corrects any of these. It says what to ask next, and offers the soonest free time as the booking question once it can."
)
@func_parameter(
    "practice_area",
    "Exactly one of: 'immigration' (visas, green cards, citizenship, DACA, asylum, deportation), 'family' (divorce, custody, child support, adoption, a protective order), 'employment' (firing, discrimination, harassment, wages, severance), or 'other' for a matter outside those. Empty if unchanged.",
)
@func_parameter(
    "matter",
    "What it's about in a few words from the caller ('divorce', 'H-1B visa'). Never ask for it once any matter is known. Empty if not said.",
)
@func_parameter(
    "other_party_name",
    "Family or employment only: the spouse, other parent or employer's full name for the conflict check, as the caller said it, or 'declined'. Empty for immigration or if not given.",
)
@func_parameter(
    "meeting_format",
    "Exactly 'phone', 'video' (Zoom, Teams, online) or 'in_person' (at the office). Empty if not said.",
)
@func_parameter("name", "The caller's full name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check the calendar.", 3), ("One more moment.", 3)],
)
def update_consultation(
    conv: Conversation,
    flow: Flow,
    practice_area: str,
    matter: str,
    other_party_name: str,
    meeting_format: str,
    name: str,
    phone_number: str,
):
    req = consults.request(conv)
    area = consults.norm_area(practice_area)
    if area is None:
        return (
            f"{consults.AREA_CHOICES}. Choose from what the caller said, then call again."
            f"\n\n{consults.state(conv, req)}"
        )
    if area == "other":
        conv.exit_flow()
        return (
            f'NOT HANDLED: say plainly, in these words: "{consults.REFERRAL}" Give no phone number '
            "or web address for it, offer no consultation or times, and book nothing. Then ask if "
            "there's anything else."
        )
    lead = ""
    if area and area != req["area"]:
        req["area"] = area
        if not consults.AREAS[area]["other_party"]:
            req["other_party"] = ""
        if req["format"] not in consults.AREAS[area]["formats"]:
            req["format"] = ""
    if consults.clean(matter):
        req["matter"] = consults.clean(matter)
    other = consults.clean(other_party_name)
    if (
        other
        and req["area"] in consults.AREAS
        and consults.AREAS[req["area"]]["other_party"]
    ):
        req["other_party"] = "declined" if other.lower() == "declined" else other
    if consults.clean(meeting_format):
        fmt = consults.norm_format(meeting_format)
        allowed = consults.AREAS[req["area"]]["formats"] if req["area"] else ()
        if fmt and (not allowed or fmt in allowed):
            req["format"] = fmt
        elif req["area"]:
            req["format"] = ""
            lead = (
                f"Say {req['area']} consultations are {consults.formats_words(req['area'])}, and "
                "ask which they'd prefer; carry on with the booking."
            )
    consults.take_name(req, name)
    retry = consults.take_phone(conv, req, phone_number)
    if retry:
        consults.save(conv, req)
        if req["phone_unclear"] >= consults.MAX_UNCLEAR_PHONE:
            return cant_finish(
                conv, "CONSULT_PHONE_NOT_CAPTURED", "I couldn't take your number"
            )
        return f"{retry}\n\n{consults.state(conv, req)}"
    return consults.next_step(conv, req, lead)
