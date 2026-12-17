from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, visits


@func_description(
    "The caller wants a technician to come out: a repair, no heat, no cooling or no hot water, or an estimate for new work. Also when they want a different day, time or window for a visit booked on this call, even later the same day. Call it as soon as that's clear, even if they're also giving details; then pass the details to the booking tools."
)
def start_booking(conv: Conversation):
    off = connector_flows.gate(conv, "book_visit")
    if off:
        return off
    conv.write_metric("PRIMARY_INTENT", "BOOK_VISIT")
    req = visits.request(conv)
    if conv.current_flow == "book_visit" and not req["booked"]:
        return "You're already booking this visit; carry on with the booking tools."
    conv.goto_flow("book_visit")
    if req["booked"]:
        req["offer"] = None
        visits.save(conv, req)
        when = visits.say_window(conv, req["booked"])
        return (
            f"They already have {visits.visit_words(req)} booked for {when}. If they want a "
            "different day or time, call find_visit_window with it now; the new booking replaces "
            f"the old one.\n\n{visits.request_state(conv)}"
        )
    if not req["urgent_reported"]:
        req = visits.new_request()
    visits.save(conv, req)
    return (
        "Help the caller book a visit. If they've already said what's wrong or what visit they "
        "want, the kind of work, the indoor temperature, who is home, the ZIP code or the day and time "
        "that suits, call update_visit_request with it now; if they've given their name, street "
        "address, number or the problem in their words, call update_contact with it. Do all of "
        "that before you reply. Otherwise ask what's going on. "
        f"Fees and prices come only from the tools and topics.\n\n{visits.request_state(conv)}"
    )
