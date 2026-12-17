from _gen import *  # <AUTO GENERATED>
from functions import gym


@func_description(
    "Get the weekly class timetable. Call it whenever the caller asks when a class runs or what the timetable is. To book a class, call start_booking instead."
)
@func_parameter(
    "class_type", "'spin', 'yoga', or 'other' for any other class. Empty for both."
)
def get_class_times(conv: Conversation, class_type: str):
    wanted = gym.parse_class_type(class_type)
    if str(class_type or "").strip() and not wanted:
        return "class_type must be 'spin', 'yoga', 'other' or empty for both. Call again with one."
    if wanted and wanted not in gym.CLASS_TYPES:
        names = " and ".join(gym.CLASS_TYPES)
        return (
            f"This call can only book {names} classes; whether we run others comes only from "
            "the knowledge base. Say so, then ask if they'd like one of those."
        )
    lines = [
        f"{name}: {gym.timetable_text(name)}"
        for name in gym.CLASS_TYPES
        if not wanted or name == wanted
    ]
    return (
        "The weekly timetable: "
        + "; ".join(lines)
        + f". On this call, classes can be booked up to {gym.BOOKING_WINDOW_DAYS} days ahead and "
        f"until {gym.BOOKING_CUTOFF_MINUTES // 60} hour before the start. Give the caller what they "
        "asked about, briefly, then offer to book one (call start_booking if they want to)."
    )
