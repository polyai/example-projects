from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv, policy, visits
from functions.handoff import required_handoff as handoff
from functions.utils import hours_until

READBACK_KEY = "move"
LOOKUP_KEY = "move"
ASK_WHEN = "What day would work better for you?"


def move_fields(conv, window: dict | None) -> list[tuple[str, str]]:
    """What the caller says yes to: only what changes, the new day and window."""
    now = visits.words_now(conv)
    return [
        ("day", visits.say_day(window["date"], now) if window else ""),
        ("window", visits.between(window) if window else ""),
    ]


def move_question(conv, window: dict) -> str:
    """The move question, with the late-change fee sentence first when the visit being moved
    starts inside policy_cancellation_notice and there's a policy_cancellation_fee."""
    day = visits.say_day(window["date"], visits.words_now(conv))
    visit = visits.selected_visit(conv)
    fee = (
        policy.late_fee_sentence(conv, hours_until(conv, visit), "late-change")
        if visit
        else ""
    )
    if fee:
        return f"{fee} Shall I still move your visit to {day}, arriving {visits.between(window)}?"
    return f"Shall I move your visit to {day}, arriving {visits.between(window)}?"


def move_state(conv) -> str:
    visit = visits.selected_visit(conv)
    windows = visits.looked_up(conv, LOOKUP_KEY)
    lines = [
        "Task: move an existing visit",
        "Visit: " + (visits.describe_visit(visit, conv) if visit else "not chosen yet"),
        f"Windows looked up: {len(windows)}"
        if windows
        else "Windows looked up: none yet",
    ]
    if not visit:
        nxt = "Find out which visit they mean, then call choose_visit."
    elif not windows:
        nxt = f'Ask "{ASK_WHEN}" unless they\'ve said, then call find_new_time.'
    else:
        nxt = "Offer windows from the latest find_new_time response; call reschedule_appointment with the one they choose."
    return visits.call_state(conv, lines, nxt)


@func_description(
    "Find replacement arrival windows; call on timing changes or days outside current results."
)
@func_parameter(
    "preferred_date",
    "The day they asked for as YYYY-MM-DD; 'earliest' for sooner/no day in mind.",
)
@func_parameter(
    "time_of_day",
    "'morning' or 'afternoon' if they asked for one, 'same' for the visit's own time, else 'any'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me just check what we've got.", 3), ("Nearly there.", 3)],
)
def find_new_time(
    conv: Conversation, flow: Flow, preferred_date: str, time_of_day: str
):
    if not idnv.is_verified(conv):
        return connector_flows.gate(conv, "reschedule_appointment")
    if not visits.selected_visit(conv):
        return f"First find out which visit they want to move.\n\n{move_state(conv)}"

    wrong_part = visits.part_problem(
        time_of_day, ("morning", "afternoon", "same", "any")
    )
    if wrong_part:
        return f"{wrong_part}\n\n{move_state(conv)}"
    part = str(time_of_day or "").strip().lower()
    if part == "same":
        part = visits.part_of_day(
            visits.selected_visit(conv)
        )  # the visit's own part of day
    avail = visits.lookup(
        conv,
        LOOKUP_KEY,
        str(preferred_date or ""),
        time_of_day=part,
    )

    if avail["problem"]:
        return f"{avail['problem']}\n\n{move_state(conv)}"
    if avail["mode"] == "none":
        return f'Ask: "{ASK_WHEN}" Then call this again.\n\n{move_state(conv)}'
    if not avail["windows"]:
        conv.write_metric("NO_AVAILABILITY_FOUND")
        return handoff(
            conv, "NO_AVAILABILITY_FOUND", visits.no_availability(conv), "CUSTOMER_CARE"
        )
    conv.write_metric("SLOT_OFFERED")
    text = visits.availability_text(conv, avail, "reschedule_appointment", task="move")
    return f"{text}\n\n{move_state(conv)}"
