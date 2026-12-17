import re

from _gen import *  # <AUTO GENERATED>
from functions import dates, visits

NOT_TO_HAND = (
    "I don't have typical timelines to hand, but the estimator can talk timing through at the "
    "visit."
)


@func_description(
    "Answer any timing question: when the work could start or be done, a deadline or holiday, lead time, or how long the work takes. Call it every time before answering timing, and answer only from what it returns."
)
@func_parameter(
    "question_kind",
    "'start_or_finish_date' for when it could start or be done, any date, deadline, holiday or lead time; 'work_duration' only when the caller asks how long the work itself takes.",
)
@func_parameter(
    "project_type", "kitchen, bathroom, basement, deck, or empty if not known."
)
def answer_timing_question(conv: Conversation, question_kind: str, project_type: str):
    if str(question_kind or "").strip().lower() not in (
        "start_or_finish_date",
        "work_duration",
    ):
        return (
            "question_kind must be start_or_finish_date or work_duration. Call again with one "
            "of those."
        )
    info = dates.attr(conv, "project_timeline_info")
    if not info:
        return (
            f'Say: "{NOT_TO_HAND}" Never give or guess a start, finish or duration figure, and '
            "never promise a date. Then carry on where you left off."
        )
    kind = str(question_kind or "").strip().lower()
    label = visits.PROJECT_LABELS.get(str(project_type or "").strip().lower(), "")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", info) if s.strip()]
    # How long the work takes: the sentences that name a kind of project. Lead time: the rest.
    names = re.compile(r"\b(kitchen|bathroom|basement|deck)s?\b", re.IGNORECASE)
    if kind == "work_duration":
        chosen = [s for s in sentences if names.search(s)]
        focus = (
            f"how long a {label} project usually takes once work starts"
            if label
            else "how long the work usually takes (ask what they're planning if it depends)"
        )
    else:
        chosen = [s for s in sentences if not names.search(s)]
        focus = (
            "how soon projects usually start after signing, without promising a date"
        )
    facts = " ".join(chosen or sentences)
    return (
        f'Our timing facts: "{facts}" Tell the caller {focus}, in one or two sentences from these '
        "facts only. Never give any other start, finish or duration figure, and never promise a "
        "date or deadline. Then carry on where you left off."
    )
