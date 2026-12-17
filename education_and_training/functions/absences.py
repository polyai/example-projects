"""Student absences: the reason, the days, the readback and the call-state block.

A verified caller (lax ID&V: the contact number on the student's record plus the student's
name) reports a student absent: a reason category and the first and last day. Only the
category is taken: no symptoms, diagnosis or other medical detail is asked for, repeated or
saved. It is recorded on a yes to one question naming the student, the days and the
reason.
"""

from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv

REASONS = {
    "illness": "illness",
    "appointment": "an appointment",
    "family": "a family matter",
    "other": "another reason",
}
MAX_DAYS_BACK = 14  # an absence already happened can still be reported this far back
MAX_DAYS_AHEAD = 60
READBACK_KEY = "absence"
ON_YES = (
    "On a yes or an 'okay', call report_absence again with caller_confirmed='true'."
)


@func_description("[UTIL] Absence helpers, not callable directly")
def absences(conv: Conversation):
    return "Absence helpers module."


def fresh() -> dict:
    return {"reason": "", "first": "", "last": "", "ref": ""}


def request(conv) -> dict:
    absence = conv.state.absence
    return {**fresh(), **absence} if isinstance(absence, dict) else fresh()


def save(conv, absence: dict) -> None:
    conv.state.absence = absence


def student(conv) -> dict:
    return idnv.customer(conv) or {}


def student_name(conv) -> str:
    return student(conv).get("first_name") or "the student"


def reason(value) -> str:
    """The category the model passed, if it is one of REASONS (any case); "" otherwise."""
    text = str(value or "").strip().lower()
    return text if text in REASONS else ""


def past_guide(day: date, days: int = MAX_DAYS_BACK) -> str:
    """The past dates the model needs for an absence that already started ('yesterday',
    'last Tuesday'), so it passes YYYY-MM-DD without doing calendar arithmetic."""
    back = [day - timedelta(days=n) for n in range(1, days + 1)]
    listing = ", ".join(
        f"{d.strftime('%A %B')} {d.day} = {d.isoformat()}" for d in back
    )
    return f"Past {days} days (for absences): {listing}."


def day_problem(conv, first, last) -> str:
    t = dates.today(conv)
    if first < t - timedelta(days=MAX_DAYS_BACK):
        return (
            f"{dates.say_date(conv, first)} is more than two weeks ago. Say that's too far back to "
            "report by phone and offer to take a message for the office team."
        )
    if last > t + timedelta(days=MAX_DAYS_AHEAD):
        return (
            "That's more than two months ahead. Say so and ask for the days again, or offer a "
            "message for the office team."
        )
    if last < first:
        return "The last day is before the first day. Ask for the days again."
    return ""


def say_days(conv, absence: dict) -> str:
    first, last = dates.iso(absence["first"]), dates.iso(absence["last"])
    if first == last:
        return dates.short_date(conv, first)
    return f"from {dates.short_date(conv, first)} to {dates.short_date(conv, last)}"


def missing(absence: dict) -> str:
    if not absence["first"]:
        return "which day or days the student will be off"
    if not absence["reason"]:
        return "the reason, in a word (illness, an appointment, a family matter or something else)"
    return ""


def question(conv, absence: dict) -> str:
    """'Shall I report Maya absent tomorrow, for illness'."""
    return (
        f"Shall I report {student_name(conv)} absent {say_days(conv, absence)}, for "
        f"{REASONS[absence['reason']]}"
    )


def fields(conv, absence: dict) -> list[tuple[str, str]]:
    return [
        ("first", absence["first"]),
        ("last", absence["last"]),
        ("reason", absence["reason"]),
    ]


def state(conv) -> str:
    absence = request(conv)
    gap = missing(absence)
    if absence["ref"]:
        nxt = "The absence is recorded. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call report_absence with it."
    else:
        nxt = (
            "Wait for the answer to reporting the absence. A yes or an 'okay' is a yes. A hedge or "
            "a question back: answer it, then call report_absence with caller_confirmed='false' "
            "and ask the question it gives."
        )
    lines = [
        f"Task: report {student_name(conv)} absent",
        "Days: " + (say_days(conv, absence) if absence["first"] else "not given"),
        "Reason: " + (REASONS.get(absence["reason"], "") or "not given"),
    ]
    return confirm.call_state(lines, nxt)


def next_line(conv) -> str:
    """What to do on entering the absence step."""
    absence = request(conv)
    gap = missing(absence)
    if gap:
        return (
            f"If the caller has already said the days or the reason, call report_absence with them "
            f"now. Otherwise ask for {gap}. Never ask about symptoms or medical details.\n\n"
            f"{state(conv)}"
        )
    return f"Call report_absence with caller_confirmed='false' now.\n\n{state(conv)}"
