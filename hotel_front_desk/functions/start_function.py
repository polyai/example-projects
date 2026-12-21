from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    booking_link,
    dates,
    hours,
    idnv,
    policy,
    sms_capability,
)

DEFAULT_TIMEZONE = "America/New_York"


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
    """The hotel's local time, from the `timezone` variant attribute (per site)."""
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
    """The caller ID as digits, or empty. No caller ID (a Studio chat, an in-app
    call's email address) means no caller ID, in mock mode too."""
    return idnv.read_phone(conv, conv.caller_number or "")


# What a topic reads when a fact is blank: never make the detail up.
NOT_TO_HAND = (
    "Not to hand: answer only from what you know about the hotel's website, otherwise say you "
    "don't have that detail."
)


def _attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


def set_company_copy(conv: Conversation) -> None:
    """State variables the topics, the rules and the SMS template read, so a blank attribute is
    never spoken."""
    conv.state.site_name = _attr(conv, "site_name")
    conv.state.booking_url = booking_link.url(conv)
    address = _attr(conv, "address_info") or _attr(conv, "address")
    conv.state.address_spoken = address or NOT_TO_HAND
    phone = _attr(conv, "phone_number")
    conv.state.phone_spoken = f"Our phone number is {phone}." if phone else NOT_TO_HAND
    website = booking_link.spoken_url(conv) if _attr(conv, "website_url") else ""
    conv.state.website_spoken = (
        f"Our website is {website}."
        if website
        else "Not to hand: don't mention a website."
    )
    conv.state.emergency_number = policy.emergency_number(conv)


def set_policies(conv: Conversation) -> None:
    """Spoken policy lines for the topics, from the policy_* attributes (functions/policy.py)."""
    say = hours.say_time
    conv.state.check_in_spoken = (
        f"Check-in is from {say(policy.check_in_time(conv))}, and checkout is by "
        f"{say(policy.checkout_time(conv))}."
    )
    free, latest = (
        policy.late_checkout_free_until(conv),
        policy.late_checkout_latest(conv),
    )
    weekend = policy.weekend_late_checkout_latest(conv)
    conv.state.late_checkout_spoken = (
        f"A late checkout until {say(free)} is free; until {say(latest)} it's "
        f"{policy.say_late_checkout_fee(conv, policy.late_checkout_fee(conv))} on the room."
        + (f" At weekends, {say(weekend)} at the latest." if weekend else "")
    )
    notice = policy.cancellation_notice_hours(conv)
    fee = policy.late_cancellation_fee(conv)
    after = f" After that, cancelling costs {fee}." if fee else ""
    conv.state.cancellation_spoken = (
        f"Reservations can be cancelled free of charge until {notice} hours before check-in time "
        f"({say(policy.check_in_time(conv))}) on the arrival day.{after}"
    )


def start_function(conv: Conversation):
    sms_capability.initialize(conv)
    set_time(conv)
    conv.write_metric("CALLEE_NUMBER", conv.callee_number)
    conv.state.caller_phone = _caller_phone(conv)
    set_company_copy(conv)
    set_policies(conv)

    # Lax ID&V from the caller ID: one guest on this number verifies the caller for checking,
    # cancelling or changing their stay. A new booking or a message needs no verification.
    idnv.state(conv)
    if conv.state.caller_phone:
        idnv.match_ani(
            conv,
            conv.caller_number,
            lambda phone: api_client.find_guests_by_phone(conv, phone),
        )

    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
