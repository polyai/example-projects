from _gen import *  # <AUTO GENERATED>
from functions import leads


@func_description(
    "Look up a home the caller names (address or listing number), or search our active listings by area, top price and bedrooms. Call it whenever they name or correct a home or change the search. It gives the listing facts to say and what to ask next."
)
@func_parameter(
    "home", "The address or listing number of the home, as said. Empty for a search."
)
@func_parameter("area", "The city or area to search, as said. Empty if not said.")
@func_parameter(
    "max_price",
    "Their top price in dollars, as digits, e.g. '650000'. Empty if not said.",
)
@func_parameter(
    "min_bedrooms", "The fewest bedrooms they want, as digits. Empty if not said."
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me look that up.", 3), ("One more moment.", 3)],
)
def find_home(
    conv: Conversation,
    flow: Flow,
    home: str,
    area: str,
    max_price: str,
    min_bedrooms: str,
):
    req = leads.request(conv, "buyer")
    if leads.already_booked(req) and not leads.clean(home):
        return (
            "Their appointment is already booked. To look at another home, call find_home with "
            "its address."
        )
    first_line = leads.lookup(conv, req, home, area, max_price, min_bedrooms)
    if not first_line:
        leads.save(conv, req)
        return (
            "Nothing to look up: ask for the home's address or listing number, or the area, price "
            f"range and bedrooms, then call find_home with it.\n\n{leads.request_state(conv, 'buyer')}"
        )
    if (
        req["booked"]
        and req["listing"]
        and req["booked"].get("listing_id") != req["listing"]["id"]
    ):
        # A different home after booking: a new showing, which replaces the earlier booking.
        req["offer"] = None
    return leads.offer_next(conv, req, lead=first_line)
