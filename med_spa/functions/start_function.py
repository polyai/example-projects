from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, consultations, dates, hours, idnv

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
    """The spa's local time, from the `timezone` variant attribute (per site)."""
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
    """The caller ID (see idnv.read_phone), or empty. No caller ID (a Studio chat, an in-app
    call's email address) means no caller ID, in mock mode too."""
    digits = idnv.read_phone(conv, conv.caller_number or "")
    return digits if idnv.is_valid_phone(digits) else ""


# What the rules and topics read when a field is blank: never make the detail up.
NOT_TO_HAND = "Not to hand: say you don't have that detail in front of you."


def set_company_copy(conv: Conversation) -> None:
    """Spoken contact details for the rules and topics, from the variant. Blank fields give the
    not-to-hand line, never a sample value."""
    address = consultations.attr(conv, "address_info") or consultations.attr(
        conv, "address"
    )
    phone = consultations.attr(conv, "phone_number")
    website = consultations.attr(conv, "website_url")
    parts = [f"Our phone number is {phone}." if phone else "", address]
    parts.append(f"Our website is {website}." if website else "")
    known = " ".join(p for p in parts if p)
    conv.state.contact_details = known or NOT_TO_HAND
    if known and not (phone and address):
        conv.state.contact_details += (
            " Anything else: say you don't have it in front of you."
        )
    deposit = consultations.deposit_dollars(conv)
    notice = consultations.change_notice_hours(conv)
    if not deposit:
        rule = "Deposits: not to hand; say you don't have that detail in front of you."
    elif notice:
        rule = (
            f"A {deposit}-dollar deposit secures a consultation, paid only through a link we text "
            "after booking. It's refunded when a consultation is moved or cancelled with at least "
            f"{notice} hours' notice; with less notice it's kept."
        )
    else:
        rule = (
            f"A {deposit}-dollar deposit secures a consultation, paid only through a link we text "
            "after booking."
        )
    conv.state.deposit_policy = (
        f"{rule} We see clients aged {consultations.MIN_AGE} and over."
    )


def start_function(conv: Conversation):
    # rules.txt: whether the agent may offer to take a message.
    conv.state.messages_taken = (
        "yes" if connector_flows.flow_enabled(conv, "take_message") else "no"
    )
    set_time(conv)
    conv.state.caller_phone = _caller_phone(conv)
    set_company_copy(conv)
    conv.state.emergency_number = consultations.emergency_number(
        conv
    )  # rules and topics

    # Lax ID&V from the caller ID: one client on this number verifies the caller for
    # moving or cancelling their consultations. A new booking needs no verification.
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
