from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, dates, hours, idnv, policy

DEFAULT_TIMEZONE = "America/Denver"


def _utc_now(conv) -> datetime:
    """The platform clock (Studio simulations set it), else the system clock."""
    try:
        moment = conv.clock.now_utc()
        if isinstance(moment, datetime):
            return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    except Exception as e:
        conv.log.warning(
            "Platform clock failed: using the system time",
            error_class=type(e).__name__,
            error=str(e),
        )
    return datetime.now(UTC)


def set_time(conv: Conversation):
    """The shop's local time, from the `timezone` variant attribute (per site)."""
    timezone_str = (
        getattr(conv.variant, "timezone", "") if conv.variant else ""
    ) or DEFAULT_TIMEZONE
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


def contact_spoken(conv) -> str:
    """The shop's phone number and where it is, for the rules. A blank attribute is never
    spoken: the agent says it doesn't have that detail to hand."""
    phone = shop.attr(conv, "phone_number")
    where = shop.attr(conv, "address_info")
    said = (
        f"our phone number is {phone}."
        if phone
        else "you don't have our phone number to hand."
    )
    said = said[0].upper() + said[1:]
    said += f" {where}" if where else " You don't have our address to hand."
    return said


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    conv.state.contact_spoken = contact_spoken(conv)
    conv.state.emergency_number = policy.emergency_number(conv)
    conv.state.caller_phone = _caller_phone(conv)

    # Lax ID&V from the caller ID: one customer on this number verifies the caller for a
    # repair status check. A new booking, a tow-in or a message needs no verification.
    idnv.state(conv)
    if conv.state.caller_phone:
        idnv.match_ani(
            conv,
            conv.caller_number,
            lambda phone: api_client.find_customers_by_phone(conv, phone),
        )

    # Out of hours, the call goes on as normal: only transfers change (functions/handoff.py).
    conv.state.is_ooh = not hours.is_open_at(
        conv, datetime.fromisoformat(conv.state.now_iso)
    )
    if conv.state.is_ooh:
        conv.write_metric("OOH", write_once=True)
