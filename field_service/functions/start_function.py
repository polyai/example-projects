from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv, sms_capability
from functions.clock import local_now
from functions.in_hours import in_hours
from functions.utils import site_timezone, variant_attr


def set_time(conv: Conversation):
    timezone_str, timezone = site_timezone(conv)

    now = local_now(conv, timezone)
    conv.state.timezone = timezone_str
    conv.state.datetime_now = now
    conv.state.today_iso = now.date().isoformat()
    conv.state.formatted_date_time = now.strftime("%A, %B %d, %Y at %I:%M %p")
    conv.state.date_guide = date_guide(now.date())


def date_guide(today) -> str:
    """Dates the model needs to turn "Friday", "later this week" or "next week" into
    YYYY-MM-DD without doing calendar arithmetic itself, and how to pass the day to tools."""
    days = [today + timedelta(days=n) for n in range(1, 15)]
    this_week = [d for d in days if d.isocalendar()[1] == today.isocalendar()[1]]
    next_monday = next(d for d in days if d.weekday() == 0)
    listing = ", ".join(
        f"{d.strftime('%A %B')} {d.day} = {d.isoformat()}" for d in days[:8]
    )
    rest = ", ".join(d.isoformat() for d in this_week) or "none (today is the last day)"
    return (
        f"Today is {today.strftime('%A %B')} {today.day} = {today.isoformat()}. "
        f"Next 8 days: {listing}. Rest of this week: {rest}. "
        f"Next week starts Monday {next_monday.isoformat()}. "
        "Work out the date the caller means from these and pass it to tools as YYYY-MM-DD, or "
        "'earliest' when they have no day in mind; if they name only a week, find out which "
        "day. Tools read the day back with its weekday: if that clashes with what they said, "
        "check with them which they meant."
    )


# Said when the caller asks for a contact detail the variant leaves blank: never a sample or
# a guess, and the template's usual offer of the team.
CONTACT_NOT_TO_HAND = (
    "not to hand; if they ask for it, say you don't have it in front of you, never a guess. "
    "If that leaves them stuck, offer to put them through to a colleague"
)
TEXT_LINK_OFFER = (
    "You can do that in your online account. Would you like me to text you the link?"
)
NO_LINK_OFFER = (
    "Say you don't have a link to hand. If you cannot help them another way, offer to put them "
    "through to a colleague; if they accept, hand the call off."
)


def contact_details(conv: Conversation) -> str:
    """The rules' contact line, built from the variant so a blank attribute is never rendered:
    each detail that's set, and for each one that isn't, that it's not to hand."""
    phone = variant_attr(conv, "phone_number")
    where = variant_attr(conv, "address_info")
    address = variant_attr(conv, "address")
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


def _caller_phone(conv: Conversation) -> str:
    """The caller ID as ten digits, or "" when there is none. No caller ID (a Studio chat or
    simulation without a caller number, an in-app call's email address) is never treated as a
    fixture account, in mock mode or not: verification asks."""
    digits = idnv.read_phone(conv, conv.caller_number or "")
    return digits if idnv.is_valid_phone(digits) else ""


def start_function(conv: Conversation):
    sms_capability.initialize(conv)
    set_time(conv)
    conv.state.caller_phone = _caller_phone(conv)
    # The SMS templates can only read state variables, not variant attributes.
    conv.state.site_name = variant_attr(conv, "site_name")
    conv.state.customer_portal_url = variant_attr(conv, "customer_portal_url")
    # The portal topics say this: a text offer only when there's a link to text.
    conv.state.portal_offer = (
        (
            TEXT_LINK_OFFER
            if all(
                sms_capability.ready(conv, name)
                for name in (
                    "balance-due",
                    "update-billing-info",
                    "pay-online",
                    "auto-payment",
                )
            )
            else "You can do that in your online account. I can help you with the steps over the phone."
        )
        if conv.state.customer_portal_url
        else NO_LINK_OFFER
    )
    conv.state.contact_details = contact_details(conv)

    # Lax ID&V from the caller ID: one account on this number verifies the caller.
    idnv.state(conv)
    if conv.state.caller_phone:
        idnv.match_ani(
            conv,
            conv.caller_number or "",
            lambda phone: api_client.find_customers_by_phone(conv, phone),
        )

    conv.state.is_ooh = not in_hours(conv)
    if conv.state.is_ooh:
        conv.write_metric("OOH")
        conv.state.hours_mode_instructions = (
            "## Out of hours\n"
            "The office is closed. You can still book, check, move and cancel visits and answer "
            "questions. Anything that needs a person still goes to handoff, which says the office "
            "is closed; the emergency team and the safety lines work at any hour."
        )
    else:
        conv.state.hours_mode_instructions = ""
