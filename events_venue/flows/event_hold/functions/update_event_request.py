from _gen import *  # <AUTO GENERATED>
from functions import dates, holds, venue


@func_description(
    "Save the details of a new event and check the date: the kind of event, the date, the guest count and the budget. Call it whenever the caller gives or changes any of these. Once the event, date and guest count are in, it checks the date and tells you what to say."
)
@func_parameter(
    "event_type",
    "What they're planning: wedding (a wedding, reception, engagement or rehearsal dinner), corporate (a company event, conference, meeting, offsite or launch), party (a birthday, anniversary, holiday party, graduation or reunion), fundraiser (a gala, charity or benefit event, an auction), or other. Empty if not said.",
)
@func_parameter(
    "event_date",
    "The date as YYYY-MM-DD, from the date guide; for a date further out, work it out from what they said, and ask if the weekday and date they gave don't match. Empty if not said.",
)
@func_parameter(
    "guest_count",
    "How many guests, as digits, e.g. '140' ('about a hundred and forty' is '140'). Empty if not said.",
)
@func_parameter(
    "budget_range",
    "Their budget in their words, e.g. 'about 25 thousand dollars'. Empty if not said.",
)
def update_event_request(
    conv: Conversation,
    flow: Flow,
    event_type: str,
    event_date: str,
    guest_count: str,
    budget_range: str,
):
    req = holds.request(conv)
    if req["ref"]:
        return (
            f"This caller already has hold {req['ref']}; there's one hold per caller. Don't place "
            "another. Offer to take a message for the events team about a second date."
        )
    kind = holds.event_type(event_type)
    if not dates.blank(event_type) and not kind:
        return (
            f"event_type must be one of {', '.join(venue.EVENT_TYPES)}. Pick the one that fits "
            f"what the caller said, then call again.\n\n{holds.state(conv)}"
        )
    guests = venue.guests(guest_count)
    if not dates.blank(guest_count) and not guests:
        return (
            "guest_count must be a whole number of guests as digits, e.g. '140'. Ask roughly how "
            f"many if it isn't clear, then call again.\n\n{holds.state(conv)}"
        )
    day = None
    if not dates.blank(event_date):
        day, error = dates.check_day(conv, event_date)
        if error:
            return f"{error}\n\n{holds.state(conv)}"
    if kind:
        req["event_type"] = kind
    if day:
        req["date"] = day.isoformat()
    if guests:
        req["guests"] = guests
    budget = " ".join(str(budget_range or "").split())
    if not dates.blank(budget):
        req["budget"] = budget
    holds.check(conv, req)
    return holds.next_or_question(conv, req)
