from _gen import *  # <AUTO GENERATED>
from functions import messages


@func_description(
    "Take a message for a team. Billing and account questions (invoices, charges, plans, cancellations, refunds) are always a message for billing. Also partnerships, press, job applicants, a caller who wants a person when no one can take the call, or anything else the tools can't do."
)
@func_parameter(
    "recipient",
    "Exactly one of 'billing', 'partnerships', 'press', 'careers' (job applicants) or 'team' (anything else).",
)
def start_message(conv: Conversation, recipient: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    return messages.start(conv, recipient)
