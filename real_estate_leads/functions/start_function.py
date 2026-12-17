from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, dates, hours, idnv, policy

DEFAULT_TIMEZONE = "America/Denver"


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
    """The brokerage's local time, from the `timezone` variant attribute (per office)."""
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


def set_company_copy(conv: Conversation) -> None:
    """Spoken company facts for the topics, which read these state variables, never an
    attribute that can be blank: a blank gives a not-to-hand line, never a made-up value."""
    spoken = dates.attr(conv, "address_info")
    written = dates.attr(conv, "address")
    conv.state.address_spoken = spoken or (
        f"Our office is at {written}." if written else NO_ADDRESS
    )
    phone = dates.attr(conv, "phone_number")
    conv.state.phone_spoken = f"Our office number is {phone}." if phone else NO_PHONE
    areas = policy.areas(conv)
    conv.state.areas_spoken = (
        f"Our agents cover {', '.join(areas[:-1]) + ' and ' + areas[-1] if len(areas) > 1 else areas[0]}."
        if areas
        else NOT_TO_HAND
    )


NOT_TO_HAND = (
    "Not to hand: answer only from what you know about the brokerage, otherwise say you don't "
    "have that detail."
)
NO_ADDRESS = "Not to hand: say you don't have the office address in front of you."
NO_PHONE = "Not to hand: say you don't have the office number in front of you."


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    set_company_copy(conv)
    conv.state.caller_phone = _caller_phone(conv)
    conv.state.buyer_request = None
    conv.state.seller_request = None
    conv.state.urgent_report = None
    conv.state.office_message = None
    conv.state.safety_repeat = ""
    open_now = hours.is_open_at(conv, datetime.fromisoformat(conv.state.now_iso))
    conv.state.is_ooh = not open_now
    if not open_now:
        conv.write_metric("OOH", write_once=True)
