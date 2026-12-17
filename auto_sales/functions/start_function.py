from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import (
    connector_flows,
    dates,
    deposits,
    hours,
    idnv,
    policy,
    sms_capability,
)

DEFAULT_TIMEZONE = "America/New_York"

# What a topic reads when a fact is blank: never make the detail up.
NOT_TO_HAND = (
    "Not to hand: answer only from what you know about the dealership, otherwise say you don't "
    "have that detail and offer to take a message for the sales team."
)


def _utc_now(conv) -> datetime:
    """Now, from conv.clock: the only time source a Studio test's simulated_at can pin."""
    moment = conv.clock.now()
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def set_time(conv: Conversation):
    """The dealership's local time, from the `timezone` variant attribute (per site)."""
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


def set_facts(conv: Conversation) -> None:
    """Spoken facts for the topics and rules. A blank attribute gives NOT_TO_HAND, never a value."""
    address = policy.text(conv, "address_info") or policy.text(conv, "address")
    phone = policy.text(conv, "phone_number")
    conv.state.address_spoken = address or NOT_TO_HAND
    conv.state.phone_spoken = phone or NOT_TO_HAND
    conv.state.contact_line = " ".join(
        x
        for x in (
            f"Our address, when asked: {address}" if address else "",
            f"Our phone number, when asked: {phone}" if phone else "",
        )
        if x
    )
    website = deposits.spoken_website(conv)
    conv.state.website_spoken = website or NOT_TO_HAND
    hold = policy.hold_sentence(conv)
    if hold and deposits.can_text(conv):
        hold += " The link is texted to the caller."
    elif hold and website:
        hold += (
            f" The deposit is paid on our website, {website}, from the car's listing."
        )
    elif hold:
        hold += " The sales team arranges the deposit."
    conv.state.deposit_spoken = hold or NOT_TO_HAND
    ahead = policy.booking_horizon_days(conv)
    drive = policy.test_drive_bring(conv)
    conv.state.test_drive_spoken = (
        f"Test drives run during sales hours and can be booked from an hour ahead up to {ahead} "
        "days out." + (f" Please bring {drive}." if drive else "")
    )
    bring = policy.appraisal_bring(conv)
    conv.state.appraisal_spoken = (
        f"Trade-in appraisals can be booked up to {ahead} days out."
        + (f" Please bring {bring}." if bring else "")
    )


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    sms_capability.initialize(conv)
    set_time(conv)
    conv.write_metric("CALLEE_NUMBER", conv.callee_number)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.site_name = dates.attr(conv, "site_name")
    conv.state.appointment = None
    conv.state.deposit = None
    conv.state.message = None
    conv.state.heard_cars = None
    conv.state.last_car = None
    conv.state.deposit_link_url = ""
    set_facts(conv)
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
