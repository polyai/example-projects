from _gen import *  # <AUTO GENERATED>
from functions import leads
from functions.handoff import required_handoff


@func_description(
    "Save what the buyer tells you: whether they work with another agent, pre-approval or cash, when they'd move, their name, and the best number to reach them. Call it whenever the caller gives or corrects any of these. It says what to ask next, and offers a slot once it can."
)
@func_parameter(
    "has_agent",
    "'true' if they already work with another real estate agent, 'false' if not. Empty if not asked yet.",
)
@func_parameter(
    "financing",
    "'preapproved' (they have a mortgage pre-approval), 'cash' (paying cash) or 'not_yet' (not pre-approved yet). Empty if not said.",
)
@func_parameter(
    "timeline",
    "When they'd move: 'within_3_months', '3_to_6_months', 'over_6_months' or 'not_sure'. Empty if not said.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '7205550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
def update_buyer(
    conv: Conversation,
    flow: Flow,
    has_agent: str,
    financing: str,
    timeline: str,
    name: str,
    phone_number: str,
):
    bad = leads.bad_values(
        has_agent=(has_agent, ("true", "false")),
        financing=(financing, leads.FINANCING),
        timeline=(timeline, leads.TIMELINES),
    )
    if bad:
        return bad
    req = leads.request(conv, "buyer")
    agent = leads.yes_no(has_agent)
    fin = leads.norm_financing(financing)
    when = leads.norm_timeline(timeline)
    if leads.already_booked(req):
        notes = []
        if fin and fin != req["financing"]:
            req["financing"] = fin
            notes.append(f"financing {fin}")
        if when and when != req["timeline"]:
            req["timeline"] = when
            notes.append(f"moving {when}")
        if notes:
            return leads.note_after_booking(conv, req, ", ".join(notes))
        return (
            "Their appointment is already booked. To change the name or number on it, take a "
            "message for the office with start_message. Otherwise ask if there's anything else."
        )
    if not req["kind"] and req["call_offered"] and (agent is not None or fin or when):
        # Answering the qualifying questions after the buyer-call offer is going ahead with it.
        req["kind"], req["wants_visit"] = "buyer_call", True
    if req["listing"] and (agent is not None or fin or when):
        # Answering the qualifying questions about a home is going ahead with a showing.
        req["wants_visit"] = True
    if agent is not None:
        req["has_agent"] = agent
    if fin:
        req["financing"] = fin
    if when:
        req["timeline"] = when
    leads.take_name(req, name)
    retry = leads.take_phone(conv, req, phone_number)
    leads.save(conv, req)
    if retry:
        if req["phone_unclear"] >= leads.MAX_UNCLEAR_PHONE:
            return required_handoff(
                conv,
                "BUYER_PHONE_NOT_CAPTURED",
                "Sorry, I'm having trouble getting your number. Let me put you through to the "
                "office. One moment please.",
            )
        return f"{retry}\n\n{leads.request_state(conv, 'buyer')}"
    return leads.offer_next(conv, req)
