from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, homes, messages


@func_description(
    "Take a message for the office: a resident's rent, lease, parking or noise question; a prospect's interest list, application, or accommodation or assistance-animal request; a caller who wants a person when nobody can take the call; or anything else the tools can't do."
)
@func_parameter(
    "topic",
    "One of: rent, lease, noise, parking, interest_list, application, accommodation, person, other.",
)
def start_message(conv: Conversation, topic: str):
    conv.write_metric("PRIMARY_INTENT", "TAKE_MESSAGE")
    gate = connector_flows.gate(conv, "take_message")
    if gate:
        return gate
    wanted = str(topic or "").strip().lower()
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        return "You're already taking this message; carry on with take_message."
    msg = messages.new_message(wanted)
    prospect = conv.state.prospect if isinstance(conv.state.prospect, dict) else {}
    if msg["topic"] == "interest_list" and homes.label(prospect.get("floor_plan", "")):
        msg["text"] = f"Interest list: {homes.label(prospect['floor_plan'])}"
    messages.save(conv, msg)
    conv.goto_flow("take_message")
    return (
        "Take a message for the office. If they've already given their name, number, building "
        "and apartment, or the message, call take_message with it now; otherwise ask for their "
        f"name. Never promise a callback or a reply time.\n\n{messages.message_state(conv)}"
    )
