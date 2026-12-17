from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import dates, hours, idnv, urgent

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
    """The company's local time, from the `timezone` variant attribute (per site)."""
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
    """The caller ID (see idnv.read_phone), or empty. No caller ID (a Studio chat, an in-app call's
    email address) means no caller ID, in mock mode too."""
    digits = idnv.read_phone(conv, conv.caller_number or "")
    return digits if idnv.is_valid_phone(digits) else ""


# Said when the caller asks for a contact detail the variant leaves blank: never a sample or a
# guess.
CONTACT_NOT_TO_HAND = (
    "not to hand; if they ask for it, say you don't have it in front of you, never a guess, and "
    "offer to take a message for the office instead"
)


def contact_details(conv: Conversation) -> str:
    """The rules' contact line, built from the variant so a blank attribute is never rendered:
    each detail that's set, and for each one that isn't, that it's not to hand."""
    phone = dates.attr(conv, "phone_number")
    where = dates.attr(conv, "address_info")
    address = dates.attr(conv, "address")
    lines = [
        f"Our phone number: {phone}."
        if phone
        else f"Our phone number: {CONTACT_NOT_TO_HAND}."
    ]
    if where:
        lines.append(f"Where we are: {where}")
    if address:
        lines.append(f"Full address: {address}.")
    if not (where or address):
        lines.append(f"Our address: {CONTACT_NOT_TO_HAND}.")
    return " ".join(lines)


def start_function(conv: Conversation):
    set_time(conv)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.contact_details = contact_details(conv)
    conv.state.emergency_number = urgent.emergency_number(
        conv
    )  # rules and step prompts
    conv.state.visit_request = None
    conv.state.urgent_report = None
    conv.state.office_message = None
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
