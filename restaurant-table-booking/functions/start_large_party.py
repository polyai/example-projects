from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.check_availability import (
    _reset_cross_sell,
    large_party_inquiry_result,
    over_max_party_handoff,
)
from functions.config_utils import (
    _parse_large_party_handling,
    get_large_party_service_type,
    get_max_party_size,
    get_private_events_enabled,
)
from functions.large_party_service import get_large_party_service
from functions.phone_confirmation_utils import reset_phone_validation
from functions.result_helpers import unwrap_tool_result
from functions.write_confirmation_utils import withdraw_pending


@func_description(
    "Immediately enter private dining, venue hire or private event inquiry, or a party the booking tool says is too large to book directly. For a table request of any size, use start_make_booking first: it checks the venue's party-size limit, so never judge a table too large yourself."
)
@func_parameter("party_size", "The number of guests, or 0 if the caller hasn't said.")
@func_parameter(
    "private_event",
    "True for private dining, venue hire, a buyout or a private event, whatever the size; false for a table.",
)
def start_large_party(conv: Conversation, party_size: int, private_event: bool):
    if not private_event:
        return _table_request(conv, party_size)
    off = connector_flows.switched_off(conv, "large_party")
    if off:
        return off
    # A restaurant-handoff site takes no inquiry: hand off now, not after collecting details.
    # The flow's handle_private_dining_inquiry decides the same way and gives the same reason;
    # a site with no large_party_handling, or one that hosts no private events, still goes
    # there for its private dining answer.
    if (
        get_private_events_enabled(conv)
        and _parse_large_party_handling(conv) is not None
        and get_large_party_service_type(conv) == "restaurant"
    ):
        return get_large_party_service(conv).do_handoff("private_dining")
    _enter_flow(conv)


def _table_request(conv: Conversation, party_size):
    """A table, not an event: booking takes one the site can seat and asks an unknown size;
    one over the limit gets the booking path's over-limit result."""
    try:
        size = int(party_size)
    except (ValueError, TypeError):
        size = 0
    if size < 1:
        return (
            "A table request goes through booking, which asks the party size and checks it "
            "against the limit. Call start_make_booking now."
        )
    # As at a new availability check: the restaurant the caller rang, not a sister site
    # offered earlier, with no sister-site results still queued.
    _reset_cross_sell(conv)
    conv.state.pop("cross_sell_queued_results", None)
    max_party = get_max_party_size(conv)
    if size <= max_party:
        return (
            f"A table for {size} can be booked directly. Call start_make_booking now "
            f"and book a table for {size}."
        )
    off = connector_flows.switched_off(conv, "large_party")
    if off:
        return off
    conv.state.requested_party_size = size
    # Returned whole, so a deflection's line is spoken and ends the turn.
    handoff = over_max_party_handoff(conv)
    if handoff is not None:
        return handoff
    _enter_flow(conv)
    return unwrap_tool_result(large_party_inquiry_result(conv, size, max_party))


def _enter_flow(conv: Conversation):
    if conv.current_flow != "large_party":
        reset_phone_validation(conv, "inquiry")
        # A read-back from an earlier visit to a task isn't an answer waiting now.
        withdraw_pending(conv)
    conv.goto_flow("large_party")
