from _gen import *  # <AUTO GENERATED>
from functions import absences, api_client, confirm, dates
from functions.handoff import required_handoff as handoff


@func_description(
    "Report the verified student absent. Call it whenever the caller gives or corrects the days or the reason; it gives you the question, and records the absence when called again after a yes."
)
@func_parameter(
    "reason",
    "The category: illness (sick, unwell), appointment (doctor, dentist, hospital), family (a family matter), or other (anything else). Only the category: never symptoms, a diagnosis or any other medical detail. Empty if not given.",
)
@func_parameter(
    "first_day",
    "The first day off as YYYY-MM-DD, from the date guide (it lists past days too, for 'yesterday' or 'last Monday'). Empty if not given.",
)
@func_parameter(
    "last_day",
    "The last day off as YYYY-MM-DD, if more than one day. Empty for a single day.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
def report_absence(
    conv: Conversation,
    flow: Flow,
    reason: str,
    first_day: str,
    last_day: str,
    caller_confirmed: str,
):
    absence = absences.request(conv)
    if absence["ref"]:
        return "The absence is already recorded; don't record it again. Ask if there's anything else."
    category = absences.reason(reason)
    if not dates.blank(reason) and not category:
        return (
            f"reason must be one of {', '.join(absences.REASONS)}: the category only. Pick the "
            f"one that fits what the caller said, then call again.\n\n{absences.state(conv)}"
        )
    if category:
        absence["reason"] = category
    start = first_day if not dates.blank(first_day) else absence["first"]
    if not dates.blank(start) and (
        not dates.blank(first_day) or not dates.blank(last_day)
    ):
        end = last_day if not dates.blank(last_day) else start
        first, last, error = dates.check_range(conv, start, end, past_ok=True)
        if error:
            return f"{error}\n\n{absences.state(conv)}"
        problem = absences.day_problem(conv, first, last)
        if problem:
            absences.save(conv, absence)
            return f"{problem}\n\n{absences.state(conv)}"
        absence["first"], absence["last"] = first.isoformat(), last.isoformat()
    absences.save(conv, absence)
    gap = absences.missing(absence)
    if gap:
        return (
            f"Saved so far. Ask for {gap}, then call report_absence with it. Never ask about "
            f"symptoms or medical details.\n\n{absences.state(conv)}"
        )

    question = absences.question(conv, absence)
    fields = absences.fields(conv, absence)
    if not confirm.readback_is_current(conv, absences.READBACK_KEY, fields):
        confirm.readback_changes(conv, absences.READBACK_KEY, fields)
        ask = confirm.ask_yes_no(question)
        return f"NOT RECORDED YET. {ask} {absences.ON_YES}\n\n{absences.state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, absences.ON_YES)
    record = absences.student(conv)
    try:
        ref = api_client.report_absence(
            conv,
            {
                "student_id": record.get("id", ""),
                "first": absence["first"],
                "last": absence["last"],
                "reason": absence["reason"],
            },
        )
    except Exception:
        conv.log.error("report_absence failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't record that just now. Let me put you through to the office. "
            "One moment, please.",
        )
    absence["ref"] = ref
    absences.save(conv, absence)
    confirm.forget_readback(conv, absences.READBACK_KEY)
    conv.write_metric("ABSENCE_REPORTED", absence["reason"])
    conv.exit_flow()
    return (
        "RECORDED: the absence is saved. Say: \"Thanks, that's recorded: "
        f'{absences.student_name(conv)} is marked absent {absences.say_days(conv, absence)}." '
        "Then ask if there's anything else."
    )
