from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.config_utils import (
    _parse_large_party_handling,
    get_large_party_service_type,
    get_private_events_enabled,
)
from functions.large_party_service import get_large_party_service


@func_description(
    "Call when the user asks about private dining, hiring the restaurant, or hosting a private event. Follow the return: answer the FAQ, transfer, or collect details and call handle_submit_large_party_inquiry."
)
def handle_private_dining_inquiry(conv: Conversation, flow: Flow):
    off = connector_flows.switched_off(conv, "large_party")
    if off:
        conv.exit_flow()
        return off
    if not get_private_events_enabled(conv):
        conv.write_metric("PRIVATE_EVENTS_DISABLED")
        conv.exit_flow()
        return "This venue doesn't host private events, private dining or venue hire. Tell the caller that kindly, without suggesting another venue or a team to ask. If they'd like an ordinary table, offer to help book one (a larger group still goes through start_make_booking, which checks the party-size limit)."
    if _parse_large_party_handling(conv) is None:
        conv.exit_flow()
        return _faq_response(conv)

    service_type = get_large_party_service_type(conv)

    if service_type == "restaurant":
        service = get_large_party_service(conv)
        conv.exit_flow()
        return service.do_handoff("private_dining")

    if service_type in ("tripleseat", "private_dining", "email"):
        conv.write_metric("LARGE_PARTY_INQUIRY_INITIATED", write_once=True)
        return (
            "The customer is asking about private dining or hosting a private event. "
            "This is an inquiry, not a booking. Collect their name, phone number, event date, "
            "event time, party size, and a short description of the event, then call "
            "handle_submit_large_party_inquiry. Let them know you'd be happy to pass this to the events team."
        )

    conv.exit_flow()
    return _faq_response(conv)


def _faq_response(conv: Conversation) -> str:
    return "Answer private-dining questions only with what you know about this restaurant. Never use another location's details or guess at rooms. If you don't have the detail, say you don't have specific private-dining information for this restaurant; that isn't a reason to transfer. Answering doesn't submit an event inquiry or reserve a table."
