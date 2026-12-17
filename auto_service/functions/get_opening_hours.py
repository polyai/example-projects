import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from functions import dates, hours


@func_description(
    "Get the opening hours, for the week or for one day, and whether we're open right now. Call it whenever the caller asks when we're open or closed, whether we're open now, or when they can pick their car up."
)
@func_parameter(
    "date",
    "A specific day they asked about as YYYY-MM-DD (use the date guide). Empty for the week.",
)
def get_opening_hours(conv: Conversation, date: str):
    if not hours.known(conv):
        website = shop.attr(conv, "website_url")
        where = f" Say the hours are on our website, {website}." if website else ""
        return (
            "You don't have the opening hours to hand. Say so briefly, and don't say whether "
            f"we're open or closed right now.{where} Then carry on with anything you were in the "
            "middle of."
        )
    right_now = (
        f" Right now: {hours.say_open_now(conv, dates.now(conv))} If they asked whether we're "
        "open now, say exactly that; never work it out yourself."
    )
    asked = dates.iso(date)
    if not asked and str(date or "").strip():
        return dates.NOT_A_DATE
    if asked:
        return (
            f"Tell the caller: {hours.say_day(conv, asked)}. If they only asked about opening "
            f"or closing, give just that.{right_now} Then carry on with anything you were in the "
            "middle of."
        )
    return (
        f"Our hours: {hours.summary(conv)}{right_now} Give the caller what they asked about, "
        "briefly, then carry on with anything you were in the middle of."
    )
