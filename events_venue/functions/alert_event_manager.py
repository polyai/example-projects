from _gen import *  # <AUTO GENERATED>
from functions import api_client, contact, policy

# TEMPLATE: set True once a paging or SMS service for the on-duty event manager is connected
# (api_client.send_alert). Until then the agent never says anyone was told.
CONNECTED = False
URGENT = ("medical_emergency", "fire_or_safety")
SITUATIONS = URGENT + ("event_day_problem",)


@func_description(
    "Flag an event-day situation for the on-duty event manager. For an emergency, call it at once (it tells the caller to call emergency services); never wait for a name. For a problem that isn't dangerous, call it with their name, number and what's wrong."
)
@func_parameter(
    "situation", "One of: medical_emergency, fire_or_safety, event_day_problem."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A phone number the caller gave THIS time, as digits, e.g. '6145550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter("details", "What is happening, in a few words. Empty if not said.")
def alert_event_manager(
    conv: Conversation, situation: str, name: str, phone_number: str, details: str
):
    kind = str(situation or "").strip().lower()
    kind = kind if kind in SITUATIONS else "event_day_problem"
    alert = conv.state.alert if isinstance(conv.state.alert, dict) else {}
    alert = {**contact.fresh(), "situation": kind, "details": "", "ref": "", **alert}
    if kind in URGENT:
        alert["situation"] = kind
    contact.take_name(alert, name)
    misses = contact.take_phone(conv, alert, phone_number, "false")
    if not alert["phone"] and contact.calling_number(conv):
        alert["phone"], alert["phone_from_caller_id"] = (
            contact.calling_number(conv),
            True,
        )
    said = " ".join(str(details or "").split())
    if said:
        alert["details"] = said
    conv.state.alert = alert
    urgent = alert["situation"] in URGENT
    number = policy.emergency_number(conv)

    if not urgent and not alert["ref"]:
        gaps = []
        if not alert["name"]:
            gaps.append("their name")
        if not alert["phone"] and misses < contact.MAX_UNCLEAR_PHONE:
            gaps.append("the best number to reach them")
        if not alert["details"]:
            gaps.append("what's wrong")
        if misses and misses < contact.MAX_UNCLEAR_PHONE:
            return contact.unclear_line(misses, "alert_event_manager")
        if gaps:
            return f"Before flagging it, ask for {' and '.join(gaps)}, then call alert_event_manager again."

    first = not alert["ref"]
    alert["ref"] = alert["ref"] or api_client.send_alert(
        conv,
        {
            "situation": alert["situation"],
            "name": alert["name"],
            "phone": alert["phone"],
            "details": alert["details"],
        },
    )
    conv.state.alert = alert
    conv.write_metric("EVENT_DAY_ALERT", alert["situation"])
    under = (
        f", under {contact.say_contact(alert)}"
        if alert["phone"] and not alert["phone_from_caller_id"]
        else ""
    )
    flagged = f"I've flagged this as urgent for the venue team{under}."
    if CONNECTED:
        told = "The on-duty event manager has been paged; you may say so."
    else:
        told = (
            "Paging isn't connected: never say anyone was told, notified, alerted or paged, is on "
            "the way or will call."
        )
    if urgent and first:
        # The first reply to an emergency is the tool's line, the emergency number first; the
        # alert's ref stops it being given twice.
        if alert["situation"] == "fire_or_safety":
            lead = f"Please get everyone out now and call {number} from outside."
        else:
            lead = f"Please call {number} now; they'll tell you what to do."
        return (
            f"FLAGGED ({alert['ref']}, demo record). Say this first, before anything else: "
            f'"{lead} {flagged}" {told} If they add a name, number or details, call '
            "alert_event_manager again with them."
        )
    if urgent and not CONNECTED:
        # Asked again during an emergency ("can you get the manager?"): the tool gives the line,
        # so the agent doesn't improvise "the team has been notified".
        return (
            f"ALREADY FLAGGED ({alert['ref']}). Say: \"I can't reach the manager myself, but this "
            f"is flagged as urgent for the venue team. Please stay with {number}; they'll tell you "
            f'what to do." {told}'
        )
    text = (
        f'Flagged ({alert["ref"]}, demo record). Tell the caller, in these words: "{flagged}" '
        f"{told} If they correct the number or add details, call alert_event_manager again with "
        "them."
    )
    if urgent:
        text += f" Repeat: call {number} now. Give no medical or safety instructions beyond that."
    else:
        text += " Then ask if there's anything else."
    return text
