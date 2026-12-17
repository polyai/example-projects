from _gen import *  # <AUTO GENERATED>
from functions import dates, hours


@func_description(
    "Get the front desk's hours, for the week or for one day, and whether it's staffed right now. Call it whenever the caller asks when the front desk or reception is open."
)
@func_parameter(
    "date",
    "A specific date they asked about as YYYY-MM-DD (use the date guide). Empty for the week.",
)
def get_opening_hours(conv: Conversation, date: str):
    if not hours.known(conv):
        return (
            "You don't have the front desk's exact hours to hand. Say so briefly, and don't say "
            "whether it's open or closed right now or give any times. Offer to help with a "
            "booking or their stay instead. Then carry on with anything you were in the middle of."
        )
    right_now = (
        f" Right now: {hours.say_open_now(conv, dates.now(conv))} If they asked whether it's "
        "open now, say exactly that; never work it out yourself."
    )
    asked = dates.iso(date)
    if asked:
        return (
            f"Tell the caller the front desk hours on {hours.say_day(conv, asked)}.{right_now} "
            "Then carry on with anything you were in the middle of."
        )
    return (
        f"{hours.summary(conv)}{right_now} Give the caller what they asked about, briefly, then "
        "carry on with anything you were in the middle of."
    )
