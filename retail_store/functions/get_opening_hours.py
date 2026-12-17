from _gen import *  # <AUTO GENERATED>
from functions import dates, hours


@func_description(
    "Get the opening hours, for the week or for one day, and whether we're open right now. Call it whenever the caller asks when we're open or closed, or whether we're open now."
)
@func_parameter(
    "date",
    "A specific day they asked about as YYYY-MM-DD (use the date guide). Empty for the week.",
)
def get_opening_hours(conv: Conversation, date: str):
    if not hours.known(conv):
        return (
            "You don't have the store's opening hours to hand. Say so briefly, and don't say "
            "whether we're open or closed right now or give any times. Then carry on with "
            "anything you were in the middle of."
        )
    holiday_line = (
        " Holiday hours aren't in these: answer a holiday question only from what you know "
        "about the store, else say you don't have that detail."
    )
    right_now = (
        f" Right now: {hours.say_open_now(conv, dates.now(conv))} If they asked whether we're "
        "open now, say exactly that; never work it out yourself."
    )
    asked = dates.iso(date)
    if not asked and not dates.blank(date):
        return dates.NOT_A_DATE
    if asked:
        return (
            f"Tell the caller: {hours.say_day(conv, asked).rstrip('.')}. If they only asked about opening or "
            f"closing, give just that.{right_now}{holiday_line} Then carry on with anything you "
            "were in the middle of."
        )
    return (
        f"Our hours: {hours.summary(conv)}{right_now}{holiday_line} Give the caller what they "
        "asked about, briefly, then carry on with anything you were in the middle of."
    )
