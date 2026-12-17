from _gen import *  # <AUTO GENERATED>
from functions import in_house


def housekeeping_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then find the guest's stay."""
    return in_house.entry(
        conv,
        flow,
        "housekeeping",
        "Housekeeping",
        "Call request_housekeeping with their room number and what they want, if they've said "
        "them; otherwise ask for their room number.",
    )
