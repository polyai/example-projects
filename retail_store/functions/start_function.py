from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, dates, holds, hours, idnv, policy

DEFAULT_TIMEZONE = "America/Chicago"

# What a topic reads when a store fact is blank: never make the detail up.
ADDRESS_NOT_TO_HAND = (
    "Not to hand: answer only from what you know about the store's address, otherwise say you "
    "don't have the address in front of you."
)
PHONE_NOT_TO_HAND = (
    "Not to hand: answer only from what you know about the store's phone number, otherwise say "
    "you don't have it in front of you."
)


def _utc_now(conv) -> datetime:
    """Now, from conv.clock: the only time source a Studio test's simulated_at can pin."""
    moment = conv.clock.now()
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def set_time(conv: Conversation):
    """The store's local time, from the `timezone` variant attribute (per store)."""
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
    """The caller ID as digits, or empty. No caller ID (a Studio chat, an in-app call's email
    address) means no caller ID, in mock mode too."""
    return idnv.read_phone(conv, conv.caller_number or "")


def set_store_facts(conv: Conversation) -> None:
    """Spoken store facts for topics and rules, which read these state variables, never a
    variant attribute that can be blank."""
    spoken = dates.attr(conv, "address_info") or dates.attr(conv, "address")
    conv.state.address_spoken = (
        f"Our address: {spoken}" if spoken else ADDRESS_NOT_TO_HAND
    )
    phone = dates.attr(conv, "phone_number")
    conv.state.phone_spoken = (
        f"Our phone number is {phone}." if phone else PHONE_NOT_TO_HAND
    )
    conv.state.hold_policy_spoken = holds.hold_policy(conv)
    conv.state.emergency_number = policy.emergency_number(conv)


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    conv.write_metric("CALLEE_NUMBER", conv.callee_number)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.hold = None
    conv.state.message = None
    conv.state.checked_items = []
    conv.state.demo_items = {}
    conv.state.safety_step = ""
    set_store_facts(conv)
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
        conv.state.hours_mode_instructions = (
            "The store is closed right now. You can still check stock, hold items and take "
            "messages. Don't offer to put anyone through, and don't hand the "
            "call off: say we're closed and offer to take a message."
        )
    else:
        conv.state.hours_mode_instructions = ""
