from _gen import *  # <AUTO GENERATED>
from functions import moves


@func_description(
    "Save the move: where from and to, the move date, the home size, and flights of stairs without an elevator at each end. Call it whenever the caller gives or changes any of these. It works out the range, says what to ask next, and offers a survey slot once it can."
)
@func_parameter(
    "from_city", "The town or city they're moving from, as said. Empty if not said."
)
@func_parameter(
    "to_city", "The town or city they're moving to, as said. Empty if not said."
)
@func_parameter(
    "move_date", "The move date as YYYY-MM-DD (use the date guide). Empty if not said."
)
@func_parameter(
    "home_size",
    "'studio', 'one_bedroom', 'two_bedroom', 'three_bedroom' or 'four_plus' (four bedrooms or more). Empty if not said.",
)
@func_parameter(
    "flights_from",
    "Flights of stairs without an elevator at the old home, as digits: a third-floor walk-up is '2'; '0' for an elevator or the ground floor. Empty if not said.",
)
@func_parameter(
    "flights_to",
    "Flights of stairs without an elevator at the new home, as digits; '0' for an elevator, the ground floor or no stairs. Empty if not said.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me work that out.", 3), ("One more moment.", 3)],
)
def update_move(
    conv: Conversation,
    flow: Flow,
    from_city: str,
    to_city: str,
    move_date: str,
    home_size: str,
    flights_from: str,
    flights_to: str,
):
    req = moves.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "The survey is already booked; the estimator goes over the move then. To change "
            "anything else, take a message for the office with start_message."
        )
    for key, value in (("from_city", from_city), ("to_city", to_city)):
        text = " ".join(str(value or "").split())
        if not moves.dates.blank(text):
            req[key] = text
            req[key.replace("_city", "_local")] = moves.is_local(conv, text)
    size = moves.norm_size(home_size)
    if size is None:
        return (
            f"home_size must be one of: {', '.join(moves.SIZES)}. Ask how many bedrooms the home "
            "has if it isn't clear, then call update_move with it."
        )
    flights = {
        k: moves.to_flights(v)
        for k, v in (("flights_from", flights_from), ("flights_to", flights_to))
    }
    if None in flights.values():
        return (
            "flights_from and flights_to must be a whole number in digits ('0' for an elevator, "
            "the ground floor or no stairs). Call update_move again with them."
        )
    if size:
        req["home_size"] = size
    for key, n in flights.items():
        if n != "":
            req[key] = n
    problem = moves.take_move_date(conv, req, move_date)
    moves.save(conv, req)
    if problem:
        return (
            f"NO RANGE YET. {problem} Then call update_move with the date they give.\n\n"
            f"{moves.request_state(conv)}"
        )
    return moves.offer_next(conv, req)
