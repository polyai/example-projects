from _gen import *  # <AUTO GENERATED>
from functions import visits

ASK_CHANGE = "Is there anything you'd like to change?"


def check_line(conv, visit: dict) -> str:
    """The check-a-visit readback: one sentence, then the question."""
    return f"You've got {visits.describe_visit(visit, conv)}. {ASK_CHANGE}"


def be_home_note(conv) -> str:
    """For the check task: what to say if they ask whether they need to be there, from
    policy_adult_present_required, never a made-up policy."""
    home = visits.home_line(conv)
    answer = f"Yes. {home}" if home else "No, nobody needs to be home for the visit."
    return f' If they ask whether they need to be there: "{answer}"'


@func_description("Select which upcoming visit the caller identified.")
@func_parameter(
    "visit_date",
    "Date of the visit they mean, YYYY-MM-DD; blank if they named only a time of day.",
)
@func_parameter("time_of_day", "'morning' or 'afternoon' if they said, else 'any'.")
def choose_visit(conv: Conversation, visit_date: str, time_of_day: str):
    date_text = str(visit_date or "").strip()
    if date_text and not (len(date_text) == 10 and visits.parse_date(date_text)):
        return (
            f"NOT A DATE: visit_date {visit_date!r} isn't YYYY-MM-DD. Work out the date of the "
            "visit they mean and call again with it."
        )
    wrong_part = visits.part_problem(time_of_day)
    if wrong_part:
        return wrong_part
    visit = visits.choose_visit_by_date(conv, date_text, time_of_day)
    if not visit:
        listing = "; ".join(
            visits.visit_label(a, conv) for a in visits.upcoming_visits(conv)
        )
        return (
            f"NOT CHOSEN: that doesn't pick out one visit. Their visits: {listing}. Ask which one "
            "they mean. Then call choose_visit again with whatever they say, even if it's the same "
            "as before."
        )
    task = conv.state.task
    if task == "cancel":
        from flows.cancel_appointment.functions.cancel_visit import cancel_readback

        return cancel_readback(conv)
    if task == "reschedule":
        said = visits.describe_visit(visit, conv)
        return (
            f"They mean {said}. If they've said when they'd like it instead, call find_new_time "
            "with it now ('sooner', 'earlier' or 'as soon as possible' is preferred_date="
            "'earliest'). Otherwise ask: \"What day would work better for you?\""
        )
    return f'Say: "{check_line(conv, visit)}"{be_home_note(conv)}'
