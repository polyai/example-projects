from _gen import *  # <AUTO GENERATED>
from functions import appointments


def booking_entry(conv: Conversation, flow: Flow):
    """Entry gate: unverified callers go to verify_caller and come back here."""
    conv.state.task = "book"
    gate = appointments.gate(conv, "book_appointment")
    if gate:
        return gate

    conv.write_metric("BOOKING_FLOW_INITIATED", write_once=True)
    flow.goto_step("Book Appointment", "caller verified")
    return (
        "BOOKING: reuse the caller's already supplied purpose or explicit visit type from before verification; a stated follow-up, sick visit or wellness check already supplies the type. Do not ask their reason/type again. First establish it only if neither was supplied. "
        "A condition named alone (e.g. blood pressure) supplies the reason but not the type: pass it "
        "with the type empty. A generic booking or timing request does not supply a clinical reason or type; do not "
        'infer Sick visit. If neither purpose nor explicit type was supplied, ask "What\'s the appointment for?" before '
        "availability. Otherwise call update_booking_request with the stated purpose/type and "
        "all timing already supplied. Don't bring up any appointment they already have."
    )
