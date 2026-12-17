from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, dates, messages


@func_description(
    "Take a message: where a truck is or the status of a job, billing, damage during a tow, an impounded vehicle, a tow too long to quote by phone, a service we can't quote, a caller who wants a person when they can't be put through, or anything else the tools can't do."
)
@func_parameter(
    "topic", "One of: job_status, billing, damage, impound, long_tow, other."
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    off = connector_flows.gate(conv, "take_message")
    if off is not None:
        return off
    wanted = str(topic or "").strip().lower()
    if wanted and not dates.blank(wanted) and wanted not in messages.TOPICS:
        return messages.BAD_TOPIC
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        if wanted in messages.TOPICS:
            msg["topic"] = wanted
            messages.save(conv, msg)
        return "You're already taking this message; carry on with take_message."
    messages.save(conv, messages.new_message(wanted))
    conv.goto_flow("take_message")
    return (
        "Take a message. If they've already given their name, number, a job number or the "
        "message, call take_message with it now; otherwise ask for their name. Never promise a "
        f"callback or a reply time.\n\n{messages.message_state(conv)}"
    )
