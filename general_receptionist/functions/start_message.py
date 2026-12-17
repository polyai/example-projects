from _gen import *  # <AUTO GENERATED>
from functions import messages


@func_description(
    "Take a message for the owner or the team. Also for billing, invoices, refunds, complaints, a caller who wants a person when no one can take the call, or anything else the tools can't do."
)
@func_parameter(
    "recipient",
    "Exactly 'owner' or 'team' (the team for orders, bookings, work in progress, deliveries and pickup; the owner for everything else).",
)
def start_message(conv: Conversation, recipient: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    return messages.start(conv, recipient)
