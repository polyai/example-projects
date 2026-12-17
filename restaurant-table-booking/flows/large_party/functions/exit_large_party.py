from _gen import *  # <AUTO GENERATED>
from functions.write_confirmation_utils import withdraw_pending


@func_description(
    "Call if the user no longer wants to continue with the private dining question or large-party inquiry."
)
def exit_large_party(conv: Conversation, flow: Flow):
    # A read-back left unanswered here must be asked again if the task comes back.
    withdraw_pending(conv)
    conv.write_metric("LARGE_PARTY_INQUIRY_DECLINED")
    conv.write_metric("ESCAPED_PRIMARY_INTENT")
    conv.exit_flow()
    return (
        "Continue the conversation naturally. Ask if there's anything else you can help with. "
        "If the caller later wants to go ahead with the event inquiry after all, call "
        "start_large_party again; the inquiry can't be taken outside that flow."
    )
