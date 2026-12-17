from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>
from functions import appointments, idnv, policy, sms_capability

DEFAULT_TIMEZONE = "America/New_York"


def clock_now(conv) -> datetime:
    """Now, from conv.clock: the only time source a Studio test's simulated_at can pin. Every
    time read in the template goes through here (Builder Knowledge conversation-clock.md)."""
    return conv.clock.now()


def local_now(conv: Conversation) -> tuple[str, datetime]:
    """The variant's timezone (DEFAULT_TIMEZONE if unset or invalid) and the time there."""
    variant = conv.variant
    timezone_str = (
        getattr(variant, "timezone", "") if variant else ""
    ) or DEFAULT_TIMEZONE
    try:
        timezone = ZoneInfo(timezone_str)
    except Exception as e:
        conv.log.warning(
            "Invalid timezone in config", timezone=timezone_str, error=str(e)
        )
        timezone_str, timezone = DEFAULT_TIMEZONE, ZoneInfo(DEFAULT_TIMEZONE)
    return timezone_str, clock_now(conv).astimezone(timezone)


def set_time(conv: Conversation):
    timezone_str, now = local_now(conv)
    conv.state.timezone = timezone_str
    conv.state.datetime_now = now
    conv.state.today_iso = now.date().isoformat()
    conv.state.formatted_date_time = now.strftime("%A, %B %d, %Y at %I:%M %p")
    conv.state.date_guide = date_guide(now.date())
    return now


def date_guide(today) -> str:
    """Dates the model needs to turn "Friday", "later this week" or "next week" into
    YYYY-MM-DD without doing calendar arithmetic itself."""
    days = [today + timedelta(days=n) for n in range(1, 15)]
    this_week = [d for d in days if d.isocalendar()[1] == today.isocalendar()[1]]
    next_monday = next(d for d in days if d.weekday() == 0)
    listing = ", ".join(
        f"{d.strftime('%A %B')} {d.day} = {d.isoformat()}" for d in days[:8]
    )
    rest = ", ".join(d.isoformat() for d in this_week) or "none (today is the last day)"
    return (
        f"Next 8 days: {listing}. Rest of this week: {rest}. "
        f"Next week starts Monday {next_monday.isoformat()}. "
        "Work out the date the caller means from these and pass it to tools as YYYY-MM-DD, or "
        "'earliest' when they have no day in mind. Tools read the day back with its weekday: if "
        "that clashes with what they said, check with them which they meant."
    )


def _is_ooh(conv: Conversation, now: datetime) -> bool:
    """Outside the opening_hours attribute. Never with blank hours: they never mean closed."""
    if not appointments.hours_known(conv):
        return False
    return not appointments.is_open_at(conv, now)


# What a topic reads when a policy is blank: never make the detail up.
NOT_TO_HAND = (
    "Not to hand: answer only from what you know about the clinic, otherwise say you don't "
    "have that detail."
)


def set_policies(conv: Conversation) -> None:
    """Spoken policy lines for the topics. Blank policies give NOT_TO_HAND, never a value."""
    conv.state.emergency_number = policy.emergency_number(conv)
    types = [t.lower() for t in policy.appointment_types(conv)]
    conv.state.appointment_types_spoken = (
        f"a {policy.say_list(types, 'or')}" if types else "any type of appointment"
    )
    conv.state.same_day_spoken = (
        "Same-day appointments can be booked by phone when there's a time free."
        if policy.same_day_by_phone(conv)
        else "We can't book same-day appointments over the phone. Appointments booked by phone "
        "start from tomorrow."
    )
    conv.state.first_visit_spoken = policy.first_visit_line(conv)
    conv.state.cancellation_policy_spoken = policy.cancellation_policy(conv)
    conv.state.new_patients_spoken = (
        policy.text(conv, "policy_new_customers_accepted") or NOT_TO_HAND
    )
    conv.state.telehealth_spoken = (
        policy.text(conv, "policy_telehealth_offered") or NOT_TO_HAND
    )
    conv.state.insurance_spoken = policy.insurance_line(conv) or NOT_TO_HAND
    conv.state.results_spoken = (
        policy.text(conv, "policy_results_policy") or NOT_TO_HAND
    )


def start_function(conv: Conversation):
    sms_capability.initialize(conv)
    now = set_time(conv)
    conv.write_metric("CALLEE_NUMBER", conv.callee_number)

    caller = idnv.read_phone(conv, conv.caller_number or "")
    conv.state.caller_phone = caller if idnv.is_valid_phone(caller) else ""
    # Company copy for SMS templates, which can only read state variables.
    variant = conv.variant
    conv.state.site_name = (getattr(variant, "site_name", "") or "") if variant else ""
    conv.state.address = (getattr(variant, "address", "") or "") if variant else ""
    # The hours topic reads these. With blank hours each is the not-to-hand line.
    conv.state.opening_hours_spoken = appointments.say_opening_hours(conv)
    conv.state.hours_today_spoken = appointments.say_hours_today(conv, now)
    conv.state.open_now_spoken = appointments.say_open_now(conv, now)
    # Topics read these, never a variant attribute that can be blank: a blank field gives the
    # not-to-hand line (the website only when website_url is set), never a sample value.
    conv.state.address_spoken = appointments.say_address(conv)
    conv.state.phone_spoken = appointments.say_phone(conv)
    conv.state.walk_ins_spoken = appointments.say_walk_ins(conv)
    conv.state.feedback_line = appointments.feedback_line(
        conv
    )  # Legacy operational wording.
    website = appointments.spoken_website(conv)
    conv.state.feedback_public_line = (
        f"Thanks for telling us. You can leave feedback on our website, {website}."
        if website
        else "Thanks for telling us."
    )
    # The clinic's policies (policy_* attributes, functions/policy.py), for topics.
    set_policies(conv)

    # Strict ID&V: the caller ID never verifies anyone on its own.
    idnv.state(conv)

    conv.state.is_ooh = _is_ooh(conv, now)
    if conv.state.is_ooh:
        conv.write_metric("OOH", write_once=True)
        conv.state.hours_mode_instructions = (
            "The clinic is closed right now. You can still book, check, move and cancel "
            "appointments and answer questions. Don't offer to put anyone through except the "
            "nurse or for an emergency. When the caller wants a team, hand the call off straight away "
            "with its reason: it tells them we're closed and when we're open."
        )
    else:
        conv.state.hours_mode_instructions = ""
