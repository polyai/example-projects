from _gen import *  # <AUTO GENERATED>
from functions import in_house


def late_checkout_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then find the guest's stay."""
    return in_house.entry(
        conv,
        flow,
        "late_checkout",
        "Late Checkout",
        "Call request_late_checkout with their room number and the time they want, if they've "
        "said them; otherwise ask for their room number.",
    )
