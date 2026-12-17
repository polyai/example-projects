from _gen import *  # <AUTO GENERATED>
from functions import leads


@func_description(
    "A prospect, not yet a customer: wants a demo, pricing, a trial or to talk to sales about buying. Call it as soon as you know, before asking anything."
)
@func_parameter(
    "need",
    "What they're looking for, briefly in their words, e.g. 'pricing for about fifty users'. Empty if not said.",
)
def start_sales_enquiry(conv: Conversation, need: str):
    conv.write_metric("PRIMARY_INTENT", "SALES_ENQUIRY")
    return leads.start(conv, need)
