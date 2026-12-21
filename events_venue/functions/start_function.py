from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, dates, hours, idnv, policy, venue

DEFAULT_TIMEZONE = "America/Chicago"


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
    """The venue's local time, from the `timezone` variant attribute (per site)."""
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


NOT_TO_HAND = (
    "Not to hand: answer only from what you know about the venue, otherwise say you don't have "
    "that detail."
)
NO_ADDRESS = "Not to hand: say you don't have the venue's address in front of you."
NO_PHONE = "Not to hand: say you don't have the venue's number in front of you."


def set_company_copy(conv: Conversation) -> None:
    """Spoken venue facts for the topics and rules, which read these state variables, never an
    attribute that can be blank: a blank gives a not-to-hand line, never a made-up value."""
    spoken = dates.attr(conv, "address_info")
    written = dates.attr(conv, "address")
    conv.state.address_spoken = spoken or (
        f"We're at {written}." if written else NO_ADDRESS
    )
    phone = dates.attr(conv, "phone_number")
    conv.state.phone_spoken = f"Our number is {phone}." if phone else NO_PHONE
    known = venue.spaces(conv)
    labels = [
        f"the {s['label']} (up to {s['capacity']} guests)" for s in known.values()
    ]
    conv.state.spaces_spoken = (
        "Our spaces: "
        + (
            ", ".join(labels[:-1]) + " and " + labels[-1]
            if len(labels) > 1
            else labels[0]
        )
        + "."
        if labels
        else NOT_TO_HAND
    )
    conv.state.emergency_number = policy.emergency_number(conv)
    hold = policy.say_days(policy.hold_days(conv))
    conv.state.hold_policy_spoken = (
        f"A tentative hold keeps a date for {hold}. A hold isn't a booking: our events team "
        "confirms bookings."
    )
    notice = policy.say_days(policy.min_notice_days(conv))
    months = policy.say_months(policy.horizon_months(conv))
    conv.state.booking_window_spoken = (
        f"Dates can be checked and held on the phone from {notice} to {months} ahead. To check "
        "any date, call start_event_inquiry: its tool decides."
    )


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    set_company_copy(conv)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.hold = None
    conv.state.tour = None
    conv.state.message = None
    conv.state.alert = None
    conv.state.discount_requests = 0
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
