from _gen import *  # <AUTO GENERATED>
from functions import visits


def goodbye(conv) -> str:
    """The goodbye: 'we'll see you on Thursday' when a visit was booked or moved this call. A
    line that must be heard (a safety line) is said again first."""
    seen = conv.state.see_you_date
    if seen:
        day = visits.short_day(seen, visits.words_now(conv))
        when = {"tomorrow": "tomorrow", "today": "later today"}.get(day, f"on {day}")
        line = f"Thanks so much for calling, and we'll see you {when}!"
    else:
        line = "Thanks so much for calling, and have a lovely day!"
    must = conv.state.must_hear
    if must:
        conv.state.must_hear = ""
        return f"{must} {line}"
    return line


def hang_up_on(line: str) -> dict:
    """The goodbye before a hang-up, when the last thing the caller must hear is a safety line
    that sends them out of the house (report_hazard): the line, then the call ends."""
    return {"utterance": line, "hangup": True}


@func_description("End after caller says nothing else is needed.")
def hangup(conv: Conversation):
    conv.state.handoff_to = "CONTAINED"
    return {"utterance": goodbye(conv), "hangup": True}
