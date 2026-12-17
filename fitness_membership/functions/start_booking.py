from _gen import *  # <AUTO GENERATED>
from functions import booking, connector_flows


@func_description(
    "The caller wants to book a spin or yoga class, as a member or as a trial class. Call it as soon as that's clear, even if they're also giving details."
)
@func_parameter(
    "is_member",
    "'yes' if the caller has said they're a member, 'no' if they've said they're not or asked for a trial class. Empty string if they haven't said.",
)
def start_booking(conv: Conversation, is_member: str):
    conv.write_metric("PRIMARY_INTENT", "BOOK_CLASS")
    off = connector_flows.gate(conv, "book_class", verify=False)
    if off:
        return off
    if conv.current_flow == "book_class" and not conv.state.booked_class_id:
        return "You're already booking this class; carry on with find_class and update_booking_details."
    conv.state.booking = None
    conv.state.booked_class_id = ""
    req = booking.booking_request(conv)
    said = str(is_member or "").strip().lower()
    if said in ("yes", "no"):
        req["member"] = said
    booking.save(conv, req)
    conv.goto_flow("book_class")
    if req["member"] == "yes":
        return booking.advance(conv, req, [], search=False)
    return (
        "Help the caller book a class. If they've already said spin or yoga, or a day or time, "
        "call find_class with that now. If they gave their name or a phone number, call "
        "update_booking_details with those too. Otherwise ask whether they'd like spin or yoga."
        f"\n\n{booking.request_state(conv)}"
    )
