from _gen import *  # <AUTO GENERATED>
from functions import dates, hours


@func_description(
    "Get the office's opening hours, for the week or for one day, and whether it's open right now. Call it whenever the caller asks when you're open, or whether the office is open now."
)
@func_parameter(
    "date",
    "A specific date they asked about as YYYY-MM-DD (use the date guide). Empty for the week.",
)
def get_opening_hours(conv: Conversation, date: str):
    closures = (
        " If they ask about term dates or holidays, answer only from your knowledge base, or "
        "say you don't have that detail."
    )
    if not hours.known(conv):
        return (
            "You don't have the office's opening hours to hand. Say so briefly, don't say "
            "whether the office is open or closed right now, and offer to take a message for the "
            f"office team if they need the exact times.{closures} Then carry on with anything you "
            "were in the middle of."
        )
    right_now = (
        f" Right now: {hours.say_open_now(conv, dates.now(conv))} If they asked whether the "
        "office is open now, say exactly that; never work it out yourself."
    )
    day = dates.iso(date)
    if day:
        return (
            f"Tell the caller: {hours.say_day(conv, day)}.{right_now}{closures} Then carry on "
            "with anything you were in the middle of."
        )
    return (
        f"Opening hours: {hours.summary(conv)}{right_now}{closures} Give the caller what they "
        'asked about, briefly, saying every time with am or pm as written here ("7am to 6pm", '
        'never "7 to 6"), then carry on with anything you were in the middle of.'
    )
