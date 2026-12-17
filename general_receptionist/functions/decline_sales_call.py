from _gen import *  # <AUTO GENERATED>
from functions import dates, messages

DEFAULT_POLICY = "decline"


def sales_call_policy(conv) -> str:
    """'message' passes vendor pitches to the owner as a message; anything else declines. From
    the `policy_sales_calls` attribute."""
    value = dates.attr(conv, "policy_sales_calls").lower()
    return "message" if value == "message" else DEFAULT_POLICY


@func_description(
    "Politely decline a sales or spam call (someone selling the business a service, or warning that a listing 'will be suspended') and end the call. Never for customers, suppliers about an existing order, or people returning a call."
)
@func_parameter("company", "The caller's company. Empty if not given.")
def decline_sales_call(conv: Conversation, company: str):
    """TEMPLATE: connect your phone system's block list."""
    conv.log.info("Sales call", company=str(company or ""))
    conv.write_metric("SALES_CALL_DECLINED")
    if sales_call_policy(conv) == "message":
        return messages.start(conv, "owner")
    return {
        "utterance": "Thanks, but we don't take sales calls on this line. Please take this number "
        "off your list. Goodbye.",
        "hangup": True,
    }
