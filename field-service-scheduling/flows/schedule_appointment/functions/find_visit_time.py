from datetime import date, datetime

from _gen import *  # <AUTO GENERATED>
from flows.schedule_appointment.functions.update_visit_request import (
    LOOKUP_KEY,
    check_open,
    missing_detail,
    request_state,
    visit_request,
)
from functions import visits
from functions.handoff import required_handoff as handoff


@func_description(
    "Find requested/nearby or earliest arrival windows; call on timing changes or days outside current results."
)
@func_parameter(
    "preferred_date",
    "The day they asked for as YYYY-MM-DD; 'earliest' if no day in mind.",
)
@func_parameter(
    "time_of_day", "'morning' or 'afternoon' if they asked for one, else 'any'."
)
@func_parameter(
    "not_before",
    "The earliest arrival time they can do, 24-hour HH:MM ('after 5' is 17:00, 'evening' is 17:00); blank if they gave none.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just check what we've got.", 3), ("Nearly there.", 3)],
)
def find_visit_time(
    conv: Conversation,
    flow: Flow,
    preferred_date: str,
    time_of_day: str,
    not_before: str,
):
    refusal = check_open(conv)
    if refusal:
        return refusal
    req = visit_request(conv)
    missing = missing_detail(req)
    if missing:
        return f'First ask: "{missing}" Then call this again.\n\n{request_state(conv)}'

    wrong_part = visits.part_problem(time_of_day)
    if wrong_part:
        return f"{wrong_part}\n\n{request_state(conv)}"
    earliest_time = str(not_before or "").strip()
    if earliest_time and not visits.parse_hhmm(earliest_time):
        return (
            f"NOT A TIME: not_before {not_before!r} isn't 24-hour HH:MM. Work out the earliest "
            f"arrival time they can do (after 5 is 17:00) and call again, or pass blank.\n\n"
            f"{request_state(conv)}"
        )
    if conv.state.urgent_reply_pending and not visits.parse_date(
        str(preferred_date or "")
    ):
        # In the reply to the urgent offer, no date (a plain yes, or "from tomorrow") means the
        # earliest regular visit. A date the model passed is a day the caller chose.
        preferred_date = "earliest"
    conv.state.urgent_reply_pending = (
        False  # a later "tomorrow" is a day the caller chose
    )
    avail = visits.lookup(
        conv,
        LOOKUP_KEY,
        str(preferred_date or ""),
        time_of_day=str(time_of_day or "").strip().lower(),
    )

    if avail["problem"]:
        return f"{avail['problem']}\n\n{request_state(conv)}"
    if avail["mode"] == "none":
        return f"Ask when suits them, then call this again.\n\n{request_state(conv)}"
    if not avail["windows"]:
        conv.write_metric("NO_AVAILABILITY_FOUND")
        return handoff(
            conv, "NO_AVAILABILITY_FOUND", visits.no_availability(conv), "CUSTOMER_CARE"
        )
    conv.write_metric("SLOT_OFFERED")
    late = _too_late(earliest_time, avail["windows"])
    if late:
        return f"{late}{_late_offer(conv, avail)}\n\n{request_state(conv)}"
    text = visits.availability_text(conv, avail, "make_new_appointment")
    return f"{text}\n\n{request_state(conv)}"


def _late_offer(conv, avail: dict) -> str:
    """Nothing starts as late as they asked: the latest window on the day they named, then the
    nearest windows on other days, as alternatives to choose from, not the window they asked
    for."""
    windows = avail["windows"]
    day = avail.get("day") or date.fromisoformat(windows[0]["date"])
    iso = day.isoformat()
    latest = [w for w in windows if w["date"] == iso][-1:]
    others = [w for w in windows if w["date"] != iso]
    near = latest + visits.nearest(others, datetime.combine(day, datetime.max.time()))
    near = near[: visits.MAX_LISTED]
    now = visits.words_now(conv)
    text = (
        "NOT FREE: no window is as late as they asked; these are alternatives.\n"
        f"Offer:\n{visits.listing(near[: visits.OFFERED], now)}"
    )
    if near[visits.OFFERED :]:
        text += (
            "\nOnly if those don't suit them or they ask for others:\n"
            + visits.listing(near[visits.OFFERED :], now)
        )
    return (
        f"{text}\nDon't book any of them until they choose one. {visits.PICK}"
        + visits.day_check(avail)
    )


def _too_late(not_before: str, windows: list[dict]) -> str:
    """They can't do any time before every arrival window ends: that is said first, before any
    window is offered. not_before is HH:MM as the model passed it, or blank."""
    latest = max((w["end"] for w in windows), default="")
    if not latest or not not_before or not_before < latest:
        return ""
    return (
        "They asked for later than any window. First say our latest arrival window ends at "
        f"{visits.say_time(latest)}, then offer from these.\n"
    )
