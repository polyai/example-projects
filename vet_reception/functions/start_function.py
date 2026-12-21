from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, connector_flows, dates, hours, idnv

DEFAULT_TIMEZONE = "America/Los_Angeles"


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
    """The clinic's local time, from the `timezone` variant attribute (per site)."""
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


# What the rules and topics read when a field is blank: never make the detail up.
NOT_TO_HAND = "Not to hand: say you don't have that detail in front of you."
EMERGENCY_FALLBACK = "Please go to your nearest 24-hour emergency vet."


def set_company_copy(conv: Conversation) -> None:
    """Spoken lines for the rules and topics, from the variant. A blank field gives the
    not-to-hand line (or the safe emergency line), never a sample value."""
    address = appointments.attr(conv, "address_info") or appointments.attr(
        conv, "address"
    )
    phone = appointments.attr(conv, "phone_number")
    website = appointments.attr(conv, "website_url")
    parts = [f"Our phone number is {phone}." if phone else "", address]
    parts.append(f"Our website is {website}." if website else "")
    known = " ".join(p for p in parts if p)
    conv.state.contact_details = known or NOT_TO_HAND
    if known and not (phone and address):
        conv.state.contact_details += (
            " Anything else: say you don't have it in front of you."
        )
    conv.state.emergency_care_spoken = (
        appointments.attr(conv, "emergency_care_info") or EMERGENCY_FALLBACK
    )
    conv.state.cancellation_policy_spoken = (
        appointments.cancellation_policy(conv) or NOT_TO_HAND
    )


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    conv.state.caller_phone = _caller_phone(conv)
    set_company_copy(conv)

    # Lax ID&V from the caller ID: one client on this number verifies the caller for
    # moving or cancelling their pets' appointments, or a vaccine-only visit. A new booking
    # needs no verification.
    idnv.state(conv)
    if conv.state.caller_phone:
        idnv.match_ani(
            conv,
            conv.caller_number,
            lambda phone: api_client.find_clients_by_phone(conv, phone),
        )

    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
