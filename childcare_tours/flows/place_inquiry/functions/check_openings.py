from _gen import *  # <AUTO GENERATED>
from functions import center, dates, places


@func_description(
    "Save the child's details and check for a place: the birth or due date, the start month, full or part time, and any room the caller asked for. Call it whenever the caller gives or changes any of these. Once the dates and schedule are in, it decides the room, gives the weekly fee and says whether a place is open."
)
@func_parameter(
    "birth_or_due_date",
    "The child's birth date, or the due date for a baby on the way, as YYYY-MM-DD. Empty if not said.",
)
@func_parameter(
    "start_month",
    "The month they'd like the child to start, as YYYY-MM. Empty if not said.",
)
@func_parameter("schedule", "'full_time' or 'part_time'. Empty if not said.")
@func_parameter(
    "requested_room",
    "A room the caller named: infants (babies), toddlers, preschool or pre_k (pre-kindergarten). Empty if none named.",
)
def check_openings(
    conv: Conversation,
    flow: Flow,
    birth_or_due_date: str,
    start_month: str,
    schedule: str,
    requested_room: str,
):
    req = places.request(conv)
    if req["ref"]:
        return (
            f"This family is already on the waitlist ({req['ref']}). Don't add them again. Ask "
            "if there's anything else."
        )
    birth = start = None
    if not dates.blank(birth_or_due_date):
        birth, error = dates.check_day(conv, birth_or_due_date, past_ok=True)
        if error:
            return f"{error}\n\n{places.state(conv)}"
    if not dates.blank(start_month):
        start = center.month(start_month)
        if start is None:
            return (
                "start_month must be YYYY-MM (January 2027 is 2027-01). Ask which month if it "
                f"isn't clear, then call again.\n\n{places.state(conv)}"
            )
    sched = center.schedule(schedule)
    if not dates.blank(schedule) and not sched:
        return f"schedule must be 'full_time' or 'part_time'. Call again.\n\n{places.state(conv)}"
    room = center.room_named(requested_room)
    if not dates.blank(requested_room) and not room:
        return (
            f"requested_room must be one of {', '.join(center.ROOMS)}, or empty if the caller "
            f"didn't name a room. Call again.\n\n{places.state(conv)}"
        )
    if birth:
        req["birth"] = birth.isoformat()
    if start:
        req["start"] = start.isoformat()[:7]
    if sched:
        req["schedule"] = sched
    if room:
        req["asked_room"] = room
    places.check(conv, req)
    return places.next_or_question(conv, req)
