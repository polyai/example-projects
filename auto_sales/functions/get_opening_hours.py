from _gen import *  # <AUTO GENERATED>
from functions import dates, hours


@func_description(
    "Get the dealership's sales hours, for the week or for one day, and whether it's open right now. Call it whenever the caller asks when you're open, or whether you're open now."
)
@func_parameter(
    "date",
    "A specific date they asked about as YYYY-MM-DD (use the date guide). Empty for the week.",
)
def get_opening_hours(conv: Conversation, date: str):
    if not hours.known(conv):
        return (
            "You don't have the dealership's hours to hand. Say so briefly, don't say whether it's "
            "open or closed right now, and add that this line answers at any hour. Then carry on "
            "with anything you were in the middle of."
        )
    right_now = (
        f" Right now: {hours.say_open_now(conv, dates.now(conv))} If they asked whether we're "
        "open now, say exactly that; never work it out yourself."
    )
    day = dates.iso(date)
    if day is None and not dates.blank(date):
        return dates.NOT_A_DATE
    if day:
        return (
            f"Tell the caller: {hours.say_day(conv, day)}.{right_now} Then carry on with anything "
            "you were in the middle of."
        )
    return (
        f"Sales hours: {hours.summary(conv)}{right_now} This phone line answers at any hour. Give "
        "the caller what they asked about, briefly, saying every time with am or pm as written "
        'here ("9am to 8pm", never "9 to 8"), then carry on with anything you were in the middle '
        "of."
    )
