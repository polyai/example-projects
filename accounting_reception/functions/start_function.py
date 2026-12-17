from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import appointments, connector_flows, dates, emergency, hours, idnv

DEFAULT_TIMEZONE = "America/New_York"


def _utc_now(conv) -> datetime:
    """The platform clock (Studio simulations set it), else the system clock."""
    for name in ("now_utc", "now"):
        try:
            moment = getattr(conv.clock, name)()
            if isinstance(moment, datetime):
                return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
        except Exception:
            continue
    return datetime.now(UTC)


def set_time(conv: Conversation):
    """The firm's local time, from the `timezone` variant attribute (per office)."""
    timezone_str = dates.attr(conv, "timezone") or DEFAULT_TIMEZONE
    try:
        zone = ZoneInfo(timezone_str)
    except Exception as e:
        conv.log.warning(
            "Invalid timezone attribute", timezone=timezone_str, error=str(e)
        )
        timezone_str, zone = DEFAULT_TIMEZONE, ZoneInfo(DEFAULT_TIMEZONE)
    now = _utc_now(conv).astimezone(zone)
    conv.state.timezone = timezone_str
    conv.state.now_iso = now.replace(tzinfo=None).isoformat(timespec="minutes")
    conv.state.today_iso = now.date().isoformat()
    conv.state.formatted_date_time = now.strftime("%A, %B %d, %Y at %I:%M %p")
    conv.state.date_guide = dates.date_guide(now.date())


def _caller_phone(conv: Conversation) -> str:
    """The caller ID checked by the phone validator (idnv.read_phone), or empty. No caller
    ID (a Studio chat, an in-app call's email address) means no caller ID, in mock mode too."""
    return idnv.read_phone(conv, conv.caller_number or "")


def contact_details(conv) -> str:
    """Our phone number and where we are, for the rules. A blank attribute is never spoken."""
    phone = dates.attr(conv, "phone_number")
    where = dates.attr(conv, "address_info") or dates.attr(conv, "address")
    lines = [
        f"Our phone number: {phone}."
        if phone
        else "You don't have our phone number to hand.",
        f"Where we are: {where}" if where else "You don't have our address to hand.",
    ]
    return " ".join(lines)


def spoken_facts(conv) -> dict:
    """What the topics read, from the variant. A blank attribute is never spoken: the topic hears
    that the detail isn't to hand instead."""
    team = dates.attr(conv, "team_info")
    fees = dates.attr(conv, "policy_meeting_fees")
    docs = dates.attr(conv, "policy_documents_to_bring")
    return {
        "team_spoken": team or "You don't have the team's details to hand.",
        "meeting_fees_spoken": fees or "You don't have the meeting fees to hand.",
        "documents_spoken": docs or "You don't have the document list to hand.",
    }


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    conv.state.contact_details = contact_details(conv)
    conv.state.emergency_number = emergency.emergency_number(conv)
    facts = spoken_facts(conv)
    conv.state.team_spoken = facts["team_spoken"]
    conv.state.meeting_fees_spoken = facts["meeting_fees_spoken"]
    conv.state.documents_spoken = facts["documents_spoken"]
    conv.state.october_rule_spoken = appointments.october_rule_spoken(conv)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.appointment = None
    conv.state.firm_message = None
    conv.state.checklist = None
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
