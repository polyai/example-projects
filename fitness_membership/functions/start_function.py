from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, gym, hours, idnv, policy, sms_capability

DEFAULT_TIMEZONE = "America/New_York"

# What a topic or the rules read when a contact detail is blank: never a guess.
NOT_TO_HAND = (
    "not to hand; if they ask for it, say you don't have it in front of you, never a guess, and "
    "offer to take a message for the club team"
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
    """The gym's local time, from the `timezone` variant attribute (per site)."""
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
    conv.state.date_guide = date_guide(now.date())


def date_guide(today: date) -> str:
    """Dates the model needs to turn "Friday", "the 22nd" or "next week" into YYYY-MM-DD
    without doing calendar arithmetic itself."""
    next_monday = today + timedelta(days=7 - today.weekday())
    return f"{dates.date_guide(today, days=14)} Next week starts Monday {next_monday.isoformat()}."


def _caller_phone(conv: Conversation) -> str:
    """The caller ID checked by the phone validator (idnv.read_phone), or empty. No caller
    ID (a Studio chat, an in-app call's email address) means no caller ID, in mock mode too."""
    return idnv.read_phone(conv, conv.caller_number or "")


def contact_details(conv: Conversation) -> str:
    """The rules' contact line, built from the variant so a blank attribute is never rendered."""
    phone = gym.attr(conv, "phone_number")
    where = gym.attr(conv, "address_info") or gym.attr(conv, "address")
    return " ".join(
        [
            f"Our phone number: {phone}."
            if phone
            else f"Our phone number: {NOT_TO_HAND}.",
            f"Our address: {where}" if where else f"Our address: {NOT_TO_HAND}.",
        ]
    )


def freeze_policy_spoken(conv: Conversation) -> str:
    fee = policy.freeze_fee_words(conv)
    return (
        f"A membership can be frozen for {gym.FREEZE_MIN_MONTHS} to {gym.FREEZE_MAX_MONTHS} "
        f"months at a time, up to {policy.freeze_months_per_year(conv)} months a year"
        f"{', ' + fee if fee else ''}, starting from the next billing date."
    )


def set_company_copy(conv: Conversation) -> None:
    """State the topics, rules and SMS templates read, so a blank attribute is never spoken."""
    conv.state.site_name = gym.attr(conv, "site_name")
    conv.state.join_url = gym.attr(conv, "join_url")
    where = gym.attr(conv, "address_info") or gym.attr(conv, "address")
    phone = gym.attr(conv, "phone_number")
    website = gym.attr(conv, "website_url")
    conv.state.address_spoken = where or NOT_TO_HAND
    conv.state.phone_spoken = phone or NOT_TO_HAND
    conv.state.website_spoken = website or NOT_TO_HAND
    conv.state.contact_details = contact_details(conv)
    conv.state.freeze_policy_spoken = freeze_policy_spoken(conv)
    conv.state.emergency_number = policy.emergency_number(conv)


def start_function(conv: Conversation):
    sms_capability.initialize(conv)
    set_time(conv)
    set_company_copy(conv)
    conv.state.caller_phone = _caller_phone(conv)

    # Lax ID&V from the caller ID: one member on this number verifies the caller for
    # booking as a member, freezing or cancelling. A trial class, joining or a message
    # needs none.
    idnv.state(conv)
    if conv.state.caller_phone:
        idnv.match_ani(
            conv,
            conv.caller_number,
            lambda phone: api_client.find_members_by_phone(conv, phone),
        )

    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
