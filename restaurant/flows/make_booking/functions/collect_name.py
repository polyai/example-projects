from _gen import *  # <AUTO GENERATED>
from functions.customer_name_utils import guest_name_on_file_message


@func_description("After holding the slot, follow the returned name question.")
def collect_name(conv: Conversation, flow: Flow):
    offered = guest_name_on_file_message(conv)
    if offered:
        return offered
    conv.write_metric("FIRST_NAME_REQUESTED", write_once=True)
    conv.write_metric("LAST_NAME_REQUESTED", write_once=True)
    return "Ask for the customer's first and last name and how they are spelled, in one question."
