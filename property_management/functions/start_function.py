from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    connector_flows,
    dates,
    hours,
    idnv,
    policy,
    sms_capability,
)

DEFAULT_TIMEZONE = "America/Chicago"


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
    """The property manager's local time, from the `timezone` variant attribute (per site)."""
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
    conv.state.date_guide = dates.date_guide(now.date(), days=14)


def _caller_phone(conv: Conversation) -> str:
    """The caller ID checked by the phone validator (idnv.read_phone), or empty. No caller
    ID (a Studio chat, an in-app call's email address) means no caller ID, in mock mode too."""
    return idnv.read_phone(conv, conv.caller_number or "")


def set_company_copy(conv: Conversation) -> None:
    """Spoken office facts for the topics, which read these state variables, never an
    attribute that can be blank: a blank gives a not-to-hand line, never a made-up value."""
    conv.state.site_name = dates.attr(conv, "site_name")
    conv.state.emergency_number = policy.emergency_number(conv)
    spoken = dates.attr(conv, "address_info")
    written = dates.attr(conv, "address")
    conv.state.address_spoken = spoken or (
        f"The leasing and management office is at {written}." if written else NO_ADDRESS
    )
    phone = dates.attr(conv, "phone_number")
    conv.state.phone_spoken = f"The office number is {phone}." if phone else NO_PHONE


NO_ADDRESS = "Not to hand: say you don't have the office address in front of you."
NO_PHONE = "Not to hand: say you don't have the office number in front of you."


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    set_company_copy(conv)
    sms_capability.initialize(conv)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.repair = None
    conv.state.emergency = None
    conv.state.office_message = None
    conv.state.ticket_wanted = ""
    conv.state.prospect = None
    conv.state.tour = None
    conv.state.verify_pending = None
    if conv.state.caller_phone:
        # The caller ID as given: match_ani reads it with the validator itself.
        idnv.match_ani(
            conv,
            conv.caller_number,
            lambda p: api_client.find_tenants_by_phone(conv, p),
        )
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
