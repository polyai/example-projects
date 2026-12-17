import functions.company as contact
from _gen import *  # <AUTO GENERATED>
from functions import billing, hours, idnv, policy, sms_capability


def _attr(conv, name: str) -> str:
    return (getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


def _caller_phone(conv: Conversation) -> str:
    digits = idnv.read_phone(conv, conv.caller_number or "")
    return digits if idnv.is_valid_phone(digits) else ""


def greeting(company: str) -> str:
    """The greeting, as voice/configuration.yaml's welcome_message says it."""
    return (
        f"Hi, thanks for calling {company or 'us'}. You're speaking with our virtual assistant. "
        "How can I help?"
    )


def start_function(conv: Conversation):
    sms_capability.initialize(conv)
    now = hours.now(conv)
    conv.state.today_iso = now.date().isoformat()
    conv.state.formatted_date_time = now.strftime("%A, %B %d, %Y at %I:%M %p")
    conv.state.date_guide = hours.date_guide(now.date())
    conv.state.caller_phone = _caller_phone(conv)
    # SMS templates and topics can only read state variables, not variant attributes.
    company = _attr(conv, "site_name")
    conv.state.site_name = company
    conv.state.website_url = _attr(conv, "website_url")
    conv.state.website_aside = contact.website_aside(conv)  # SMS steps: " (url)" or ""
    conv.state.website_phrase = contact.website_phrase(
        conv
    )  # topics: "our website[, url]"
    # Numbers we say first, digit by digit (design section 3). Onboarding leaves them blank
    # when it can't check them: the lines below then say they aren't to hand.
    conv.state.phone_number_spoken = billing.say_phone(_attr(conv, "phone_number"))
    conv.state.fraud_line_spoken = billing.say_phone(_attr(conv, "fraud_phone_number"))
    conv.state.contact_line = contact.contact_line(conv)  # rules.txt: phone and website
    conv.state.fraud_line = contact.fraud_line(conv)  # the fraud topic
    # Topics read these sentences, so they never render a blank attribute.
    conv.state.opening_hours_line = hours.hours_line(conv)
    conv.state.address_line = contact.address_line(conv)
    # Business rules (policy_* attributes, defaults in functions/policy.py), as sentences.
    conv.state.fees_line = policy.fees_line(conv)  # fees topic
    conv.state.processing_line = policy.processing_line(
        conv
    )  # payment_processing topic
    conv.state.pending_line = policy.pending_line(conv)  # pending_transactions topic
    conv.state.payment_plan_offer = policy.payment_plan_offer(
        conv
    )  # payment_plan topic
    conv.state.payment_plan_line = policy.payment_plan_line(conv)  # payment_plan topic
    conv.state.card_limits_line = policy.card_limits(conv)  # withdrawal_limits topic
    conv.state.third_party_line = policy.third_party_line(conv)  # rules.txt
    conv.state.fees_line = policy.fees_line(conv)  # fees topic: the configured late fee
    idnv.state(conv)  # strict ID&V: the caller ID alone never verifies

    conv.functions.vc_keywords()

    # Out of hours, the call goes on as normal: only transfers change (functions/handoff.py).
    if hours.is_out_of_hours(conv, now):
        conv.write_metric("OOH_CALL", write_once=True)
