from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import absences, api_client, dates, hours, idnv, policy, sms_capability

DEFAULT_TIMEZONE = "America/New_York"

# What a topic or the rules read when a contact detail is blank: never a guess.
NOT_TO_HAND = (
    "not to hand; if they ask for it, say you don't have it in front of you, never a guess, and "
    "offer to take a message for the office team"
)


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
    """The school's local time, from the `timezone` variant attribute (per site)."""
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
    conv.state.date_guide = (
        f"{dates.date_guide(now.date())} {absences.past_guide(now.date())}"
    )


def _caller_phone(conv: Conversation) -> str:
    """The caller ID (see idnv.read_phone), or empty. No caller ID (a Studio chat, an in-app call's
    email address) means no caller ID, in mock mode too."""
    digits = idnv.read_phone(conv, conv.caller_number or "")
    return digits if idnv.is_valid_phone(digits) else ""


def contact_details(conv: Conversation) -> str:
    """The rules' contact line, built from the variant so a blank attribute is never rendered."""
    phone = dates.attr(conv, "phone_number")
    where = dates.attr(conv, "address_info") or dates.attr(conv, "address")
    return " ".join(
        [
            f"Our phone number: {phone}."
            if phone
            else f"Our phone number: {NOT_TO_HAND}.",
            f"Our address: {where}" if where else f"Our address: {NOT_TO_HAND}.",
        ]
    )


def set_company_copy(conv: Conversation) -> None:
    """State the topics and rules read, so a blank attribute is never spoken."""
    conv.state.site_name = dates.attr(conv, "site_name")
    where = dates.attr(conv, "address_info") or dates.attr(conv, "address")
    conv.state.address_spoken = where or NOT_TO_HAND
    conv.state.phone_spoken = dates.attr(conv, "phone_number") or NOT_TO_HAND
    conv.state.website_spoken = dates.attr(conv, "website_url") or NOT_TO_HAND
    conv.state.contact_details = contact_details(conv)
    conv.state.emergency_number = policy.emergency_number(conv)


def start_function(conv: Conversation):
    sms_capability.initialize(conv)
    set_time(conv)
    set_company_copy(conv)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.tour = None
    conv.state.enquiry = None
    conv.state.absence = None
    conv.state.message = None
    conv.state.flag = None
    conv.state.safety_line = None
    conv.state.emergency = None
    # Lax ID&V from the caller ID: one student on this number verifies the caller for reporting
    # an absence. Nothing else needs it.
    idnv.state(conv)
    if conv.state.caller_phone:
        idnv.match_ani(
            conv,
            conv.caller_number,
            lambda phone: api_client.find_students_by_phone(conv, phone),
        )
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
