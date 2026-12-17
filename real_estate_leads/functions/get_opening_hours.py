from _gen import *  # <AUTO GENERATED>
from functions import dates, hours

LINE = "This phone line answers at any hour, and showings and valuations can be booked now."


@func_description(
    "Get the office hours, for the week or for one day, and whether the office is open right now. Call it whenever the caller asks when we're open or closed."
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
            f"Tell the caller the office hours for {hours.say_day(conv, asked)}. If they asked "
            f"about the hours in general, give the week: {hours.summary(conv)}{right_now} "
            f"{LINE} Then carry on with anything you were in the middle of."
        )
    return (
        f"Tell the caller our office hours: {hours.summary(conv)} {LINE}{right_now} Then carry on "
        "with anything you were in the middle of."
    )
