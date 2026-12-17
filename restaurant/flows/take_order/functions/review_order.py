from _gen import *  # <AUTO GENERATED>
from functions import orders


@func_description(
    "Set the pickup time for today and check it against the opening hours and how long the order takes. Call it once the caller has finished ordering (or gave the whole order at once), and again whenever they change the pickup time or the order."
)
@func_parameter(
    "pickup_time",
    "A pickup time the caller named, as HH:MM 24-hour ('6:30pm' is '18:30'; if they didn't say am or pm and it isn't clear, ask). Empty for as soon as possible or a time from now.",
)
@func_parameter(
    "minutes_from_now",
    "For a time from now, the number of minutes as digits ('in 20 minutes' is '20', 'in half an hour' is '30'). Otherwise empty.",
)
@func_parameter(
    "pickup_date",
    "A day the caller named for pickup as YYYY-MM-DD (use the date guide). Empty for today or if none.",
)
def review_order(
    conv: Conversation,
    flow: Flow,
    pickup_time: str,
    minutes_from_now: str,
    pickup_date: str,
):
    o = orders.order(conv)
    if o["placed"]:
        return f"Order {o['placed']} is already placed. Ask if there's anything else."
    if not o["lines"]:
        return (
            "The order is empty. Ask what they'd like, and call add_item for each item."
        )
    problem = orders.set_pickup(conv, o, pickup_time, minutes_from_now, pickup_date)
    orders.save(conv, o)
    if problem:
        return f"No pickup time set. {problem}\n\n{orders.order_state(conv)}"
    if orders.missing(o):
        return orders.details_or_question(conv, o, orders.pickup_line(conv, o))
    return orders.details_or_question(conv, o)
