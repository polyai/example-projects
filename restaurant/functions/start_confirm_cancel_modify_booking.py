from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.cross_sell_utils import leave_booking
from functions.util_functions import usable_caller_id
from functions.write_confirmation_utils import withdraw_pending


@func_description(
    "Enter existing-booking lookup before confirming, cancelling or modifying."
)
def start_confirm_cancel_modify_booking(conv: Conversation):
    # A booking made or found at a sister keeps the call there; a table only being chosen doesn't.
    if not (conv.state.get("booking") or conv.state.get("bookings")):
        leave_booking(conv)
    off = connector_flows.switched_off(conv, "confirm_cancel_modify_booking")
    if off:
        return off
    # Same check as the flow's collect_phone_number, so the step never offers a caller ID that
    # can't be looked up (web chat, withheld number).
    conv.state.cca_phone_number_ask = (
        "Ask if it's okay to use the number they're calling from, or if they'd like to give a different one"
        if usable_caller_id(conv)
        else "Ask for the phone number the booking was made under"
    )
    if conv.current_flow != "confirm_cancel_modify_booking":
        # A read-back from an earlier visit to a task isn't an answer waiting now.
        withdraw_pending(conv)
    conv.goto_flow("confirm_cancel_modify_booking")
