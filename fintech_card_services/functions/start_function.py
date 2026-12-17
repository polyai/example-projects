from _gen import *  # <AUTO GENERATED>
from functions import hours, idnv, policy, sms_capability
from functions.clock import local_now

# Variant attributes copied into state for the SMS templates, which can only read state.
# A blank one renders as nothing: each sits at the end of a sentence in its template.
SMS_ATTRIBUTES = ("site_name",)

# What a topic shows for a kept fact the variant leaves blank. Topics read these state lines,
# never the attribute, so a blank value is never spoken as an empty string.
NOT_TO_HAND = "not to hand (if asked, say so; never guess)"


def _attr(conv, name: str) -> str:
    return str((getattr(conv.variant, name, "") if conv.variant else "") or "").strip()


def contact_details(conv) -> str:
    """The contact topic's phone, fraud line and website lines, each only when the variant has it.
    The fraud line's hours come from policy_fraud_line_hours."""
    phone = _attr(conv, "phone_number")
    fraud = _attr(conv, "fraud_phone_number")
    site = _attr(conv, "website_url")
    fraud_hours = policy.fraud_line_hours(conv)
    lines = [
        f"Customer service phone number: {phone}."
        if phone
        else f"Customer service phone number: {NOT_TO_HAND}.",
        f"Lost, stolen and fraud line, {fraud_hours}: {fraud}."
        if fraud
        else "Lost, stolen and fraud line: not to hand (if asked, say so; the card can be blocked "
        "on this call).",
        f"Website: {site}." if site else f"Website: {NOT_TO_HAND}.",
    ]
    return "\n".join(lines)


def set_time(conv: Conversation):
    """The call's local date and time, in the variant's timezone attribute."""
    timezone = hours.timezone(conv)
    now = local_now(conv, timezone)
    conv.state.timezone = str(timezone)
    conv.state.today_iso = now.date().isoformat()
    conv.state.formatted_date_time = now.strftime("%A, %B %d, %Y at %I:%M %p")
    conv.state.hours_note = hours.hours_note(conv, now)
    conv.state.hours_info = hours.spoken_hours(conv, now)


def set_facts(conv: Conversation):
    """The topic lines for the kept facts, decided here so a blank attribute is never rendered."""
    conv.state.contact_details = contact_details(conv)
    delivery = policy.replacement_delivery(conv)
    conv.state.replacement_note = (
        f"A new card arrives within {delivery}."
        if delivery
        else f"How long a new card takes to arrive: {NOT_TO_HAND}."
    )
    conv.state.dispute_note = (
        policy.dispute_window_line(conv)
        + "\n"
        + "How long an investigation takes and any temporary credit: if you don't have that "
        "detail, say so."
    )


def set_policies(conv: Conversation):
    """The business's card policies, for the rules and topics (functions/policy.py)."""
    conv.state.card_facts = policy.card_facts(conv)
    conv.state.someone_elses_line = policy.third_party_line(conv)
    conv.state.replacement_line = policy.replacement_line(conv)


def start_function(conv: Conversation):
    # First, so the distress line in the rules has its number even if a later step raises.
    conv.state.emergency_number = policy.emergency_number(conv)
    sms_capability.initialize(conv)
    set_time(conv)
    conv.log.info(
        "Integration attributes",
        sip_headers=conv.sip_headers,
        integration_attributes=conv.integration_attributes,
    )
    for name in SMS_ATTRIBUTES:
        setattr(conv.state, name, _attr(conv, name))
    set_facts(conv)
    set_policies(conv)

    # Strict ID&V: the caller ID never verifies on its own, so there is no caller ID match
    # here. Every card task asks for phone number, date of birth and member ID.
    idnv.state(conv)

    # The greeting is voice/configuration.yaml's welcome message ({{attr:site_name}}); this
    # function returns nothing for the model to say.
