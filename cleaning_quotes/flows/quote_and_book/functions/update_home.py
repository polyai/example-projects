from _gen import *  # <AUTO GENERATED>
from functions import cleans, dates


@func_description(
    "Save what's being priced: the kind of clean, bedrooms, bathrooms, one time or a plan, and for a move-out whether the home will be empty. Call it whenever the caller gives or changes any of these. It works out the price, says what to ask next, and offers a window once it can."
)
@func_parameter(
    "clean_type",
    "'standard', 'deep', 'move_out' or 'walkthrough' (the visit for a home too large to price by phone, once the caller accepts it). Empty if not said.",
)
@func_parameter(
    "bedrooms",
    "Number of bedrooms as digits, e.g. '3'; a studio is '1'. Empty if not said.",
)
@func_parameter(
    "full_bathrooms",
    "Number of full bathrooms as digits, e.g. '2'. If the caller isn't sure of the split, count every bathroom as full. Empty if not said.",
)
@func_parameter(
    "half_bathrooms",
    "Number of half bathrooms as digits; '0' if none. Empty if not said.",
)
@func_parameter(
    "frequency",
    "'once', 'weekly', 'every_two_weeks' or 'every_four_weeks'. Empty if not said.",
)
@func_parameter(
    "home_empty",
    "Move-out only: 'yes' if the home will be empty for the clean, 'no' if not. Empty if not said.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me work that out.", 3), ("One more moment.", 3)],
)
def update_home(
    conv: Conversation,
    flow: Flow,
    clean_type: str,
    bedrooms: str,
    full_bathrooms: str,
    half_bathrooms: str,
    frequency: str,
    home_empty: str,
):
    req = cleans.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "This clean is already booked; don't change it here. To change it, take a message for "
            "the office with start_message."
        )
    kind = cleans.enum_value(clean_type, cleans.CLEAN_TYPES)
    freq = cleans.enum_value(frequency, cleans.FREQUENCIES)
    empty = str(home_empty or "").strip().lower()
    counts = {}
    for key, value in (
        ("bedrooms", bedrooms),
        ("full_baths", full_bathrooms),
        ("half_baths", half_bathrooms),
    ):
        if dates.blank(value):
            continue
        counts[key] = cleans.to_count(value)
        if counts[key] is None:
            cleans.save(conv, req)
            return (
                "Bedrooms and bathrooms must be whole numbers as digits, e.g. '3' (a studio is "
                f"'1'). Ask the caller, then call update_home again.\n\n{cleans.request_state(conv)}"
            )
    if not dates.blank(frequency) and not freq:
        cleans.save(conv, req)
        return (
            "frequency must be 'once', 'weekly', 'every_two_weeks' or 'every_four_weeks'. Ask "
            f"which they'd like, then call update_home again.\n\n{cleans.request_state(conv)}"
        )
    if not dates.blank(empty) and empty not in ("yes", "no"):
        cleans.save(conv, req)
        return (
            "home_empty must be 'yes' or 'no'. Ask whether the home will be empty, then call "
            f"update_home again.\n\n{cleans.request_state(conv)}"
        )
    if kind:
        req["clean_type"] = kind
    req.update(counts)
    if req["full_baths"] is not None and req["half_baths"] is None:
        req["half_baths"] = 0
    if freq:
        req["frequency"] = freq
    if empty == "yes":
        req["home_empty"] = True
    elif empty == "no":
        req["home_empty"] = False
    note = ""
    if cleans.is_plan(req) and not req["clean_type"]:
        req["clean_type"] = "standard"
    if cleans.is_plan(req) and req["clean_type"] in ("deep", "move_out"):
        if req["clean_type"] == "deep":
            note = "Plans are standard cleans, and the first visit is a deep clean."
            req["clean_type"] = "standard"
        else:
            req["frequency"] = "once"
            note = "A move-out clean is one visit, not a plan."
    if req["clean_type"] == "move_out" and not req["frequency"]:
        req["frequency"] = "once"
    if req["clean_type"] == "walkthrough":
        req["frequency"] = req["frequency"] or "once"
    if not dates.blank(clean_type) and not kind:
        cleans.save(conv, req)
        return (
            "That isn't a clean we price. Ask whether they'd like a standard, deep or move-out "
            f"clean, then call update_home with it.\n\n{cleans.request_state(conv)}"
        )
    return cleans.offer_next(conv, req, lead=note)
