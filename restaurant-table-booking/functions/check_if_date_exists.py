import calendar
import datetime as dt

from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_current_time
from functions.start_function import ordinal_suffix


@func_description(
    "Silently validate calendar dates outside the supplied upcoming-date list."
)
@func_parameter("date", "Date as YYYY-MM-DD")
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=6,
    delay_responses=[("$just_a_second_utterance", 2)],
)
def check_if_date_exists(conv: Conversation, date: str):
    try:
        year, month, day = map(int, date.split("-"))
    except AttributeError, ValueError:
        return "Something is wrong with the date"
    if not 1 <= month <= 12:
        return f"Month {month} does not exist"
    spoken = f"{ordinal_suffix(day)} of {calendar.month_name[month]}"
    try:
        weekday = dt.date(year, month, day).strftime("%A")
    except ValueError, OverflowError:
        return f"{spoken} does not exist"
    if (month, day) == (2, 29):
        coming = _coming_february(conv)
        if year > coming and not calendar.isleap(coming):
            # The coming February has no 29th, so a later year is one the caller may not have said.
            return (
                f"The {spoken} {coming} does not exist. Unless the caller named {year}, say so "
                "straight away and ask which date they meant; never move a date to another year."
            )
    return (
        f"{spoken} exists, and it's on a {weekday}. Now continue with the conversation."
    )


def _coming_february(conv) -> int:
    """The year of the next 29th of February that could fall, from the site's today."""
    today = get_current_time(conv).date()
    return today.year if (today.month, today.day) <= (2, 29) else today.year + 1
