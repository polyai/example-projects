from _gen import *  # <AUTO GENERATED>
from functions import tickets


@func_description(
    "An existing customer has a problem with the product: something broken, an error, a bug, or they can't log in. Call it as soon as you know, before asking anything or giving any advice."
)
@func_parameter(
    "issue",
    "The problem, briefly in their words, e.g. 'can't log in since this morning'. Empty if not said.",
)
def start_support_ticket(conv: Conversation, issue: str):
    conv.write_metric("PRIMARY_INTENT", "SUPPORT_TICKET")
    return tickets.start(conv, issue)
