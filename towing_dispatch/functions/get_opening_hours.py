from _gen import *  # <AUTO GENERATED>
from functions import dates, hours

LINE = "This roadside line answers 24 hours a day, and a job can be logged now."


@func_description(
    "Get the office hours (billing, damage claims, impounds), for the week or for one day, and whether the office is open right now. Call it whenever the caller asks when we're open or closed."
)
@func_parameter(
    "date",
    "A specific date they asked about as YYYY-MM-DD (use the date guide). Empty for the week.",
)
def get_opening_hours(conv: Conversation, date: str):
    if not hours.known(conv):
        return (
            "Say: \"I don't have our exact office hours to hand.\" Don't say whether the office "
            f'is open or closed, and don\'t give or guess any times. Add: "{LINE}" Then carry on '
            "with anything you were in the middle of."
        )
    right_now = (
        f" Right now: {hours.say_open_now(conv, dates.now(conv))} If they asked whether we're "
        "open now, say exactly that; never work it out yourself."
    )
    asked = dates.iso(date)
    if asked is None and not dates.blank(date):
        return dates.NOT_A_DATE
    if asked:
        return (
            f"Tell the caller the office hours for {hours.say_day(conv, asked)}.{right_now} "
            f"{LINE} Then carry on with anything you were in the middle of."
        )
    return (
        f"Our office hours: {hours.summary(conv)}{right_now} {LINE} Give the caller what they "
        "asked about, briefly, then carry on with anything you were in the middle of."
    )
