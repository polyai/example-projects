from _gen import *  # <AUTO GENERATED>
from functions import dates, hours


@func_description(
    "Get the events office hours, for the week or for one day, and whether it's open right now. Call it whenever the caller asks when you're open, or whether the office is open now."
)
@func_parameter(
    "date",
    "A specific date they asked about as YYYY-MM-DD (use the date guide). Empty for the week.",
)
def get_opening_hours(conv: Conversation, date: str):
    if not hours.known(conv):
        return (
            "You don't have the office hours to hand. Say so briefly, don't say whether the "
            "office is open or closed right now, and add that this line answers at any hour. Then "
            "carry on with anything you were in the middle of."
        )
    right_now = (
        f" Right now: {hours.say_open_now(conv, dates.now(conv))} If they asked whether the "
        "office is open now, say exactly that; never work it out yourself."
    )
    day = dates.iso(date)
    if day:
        return (
            f"Tell the caller: {hours.say_day(conv, day)}.{right_now} Then carry on with anything "
            "you were in the middle of."
        )
    return (
        f"Events office hours: {hours.summary(conv)}{right_now} This phone line answers at any "
        "hour. Give the caller what they asked about, briefly, saying every time with am or pm as "
        'written here ("10am to 6pm", never "10 to 6"), then carry on with anything you were in '
        "the middle of."
    )
