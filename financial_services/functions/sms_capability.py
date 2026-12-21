"""Texts go out whenever the project has an SMS number set up for the template.

The sender is the template's number in config/sms_templates.yaml (the platform sends from its
live number in every environment). With none, no text is offered, no texting number is taken
and no text is claimed as sent.
"""

import re

from _gen import *  # <AUTO GENERATED>

UNAVAILABLE = (
    "I'm afraid I can't send texts, but I'm happy to help with it over the phone."
)
OFF_INSTRUCTIONS = (
    "You can't send texts. Never proactively offer a text or collect a mobile number for texting. "
    'If asked for a text, say: "' + UNAVAILABLE + '" '
    "Then help over the phone with the steps or facts you have. If you don't have the detail, "
    "say so; never make up steps or a link. Never claim a text was sent. This overrides any "
    "text offer elsewhere."
)


# The fictional senders templates used to ship. Agent Studio ignores an empty sender on a
# template update, so a project synced or created before they were blanked still has one.
PLACEHOLDER_SENDERS = frozenset({"+12015550100", "+15550100100"})


@func_description("[UTIL] Text message helpers, not callable directly")
def sms_capability(conv: Conversation):
    return "SMS capability helpers module."


def ready(conv, template: str = "") -> bool:
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    selected = [templates.get(template)] if template else templates.values()
    return any(
        isinstance(getattr(value, "phone_number", None), str)
        and bool(re.fullmatch(r"\+[1-9]\d{7,14}", value.phone_number))
        and value.phone_number not in PLACEHOLDER_SENDERS
        for value in selected
    )


def available_templates(conv) -> list[str]:
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    return [name for name in templates if ready(conv, name)]


TOPIC_INSTRUCTIONS = {
    "activate_card": {
        "disabled_instructions": "Explain the activation steps in this topic. If "
        "they cannot use the app or want the team to do it "
        "now, offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Offer the text: sms_id="activate_card". Can\'t use the '
        "app, or wants it done now → hand the call off"
        ".",
        "templates": ["activate_card"],
    },
    "app_general": {
        "disabled_instructions": 'If their need is unclear, ask "What do you need '
        'help with in the app?" For login or app trouble, '
        "use the app_not_working topic. For registration, "
        "explain only known registration steps; if none are "
        "known, say so. For other help, offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Not clear what they need: ask "What do you need help with in '
        "the app?\" Can't log in, or it isn't working → the "
        "app_not_working topic. Wants to register → offer the text: "
        'sms_id="mobile_app_registration". Anything else → hand the call off'
        ".",
        "templates": ["mobile_app_registration"],
    },
    "app_not_working": {
        "disabled_instructions": "For a forgotten password, explain only the "
        "reset steps you have. If you don't have them, say so. If "
        "still not working or locked out, offer the team.",
        "instructions": "Already asked for a text → start_send_sms with the "
        "sms_id now, before you reply, with no offer.\n"
        "Forgotten password → offer the text: "
        'sms_id="reset_password". Still not working, or locked '
        "out → hand the call off.",
        "templates": ["reset_password"],
    },
    "cancel_direct_debit": {
        "disabled_instructions": "Explain the cancellation steps in this "
        "topic. If they cannot use the app or "
        "online, or mean a scheduled one-off "
        "payment, offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with the "
        "sms_id now, before you reply, with no offer.\n"
        'Offer the text: sms_id="cancel_autopay". Can\'t use '
        "the app or online, or a scheduled one-off payment → "
        "hand the call off.",
        "templates": ["cancel_autopay"],
    },
    "change_address": {
        "disabled_instructions": "Explain the steps in this topic. If they want "
        "the team to do it now or mean a business address, offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Offer the text: sms_id="change_personal_address_app". '
        "Only if they say they don't have the app, "
        'offer the text: sms_id="change_personal_address_online". '
        "Wants it done now, or a business address → hand the call off"
        ".",
        "templates": ["change_personal_address_app", "change_personal_address_online"],
    },
    "change_email": {
        "disabled_instructions": "Explain the email-change steps in this topic. If "
        "they cannot use the app or online, offer the team.",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Offer the text: sms_id="change_email". Can\'t use the app '
        "or online → hand the call off.",
        "templates": ["change_email"],
    },
    "change_statement": {
        "disabled_instructions": "Explain the statement-preference steps in this "
        "topic. If they cannot do it online, offer the "
        "team.",
        "instructions": "Already asked for a text → start_send_sms with the "
        "sms_id now, before you reply, with no offer.\n"
        'Offer the text: sms_id="change_statement". Can\'t do it '
        "online → hand the call off"
        ".",
        "templates": ["change_statement"],
    },
    "delete_payee": {
        "disabled_instructions": "Explain the payee-deletion steps in this topic. If "
        "they cannot use the app or online, offer the team.",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Offer the text: sms_id="delete_payee". Can\'t use the app '
        "or online → hand the call off.",
        "templates": ["delete_payee"],
    },
    "forgot_customer_number": {
        "disabled_instructions": "Say where to find a customer number only "
        "from your knowledge base. If you don't have it, or they tried and still "
        "cannot get it, offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with "
        "the sms_id now, before you reply, with no offer.\n"
        'Offer "I can text you the steps to get it. Would you '
        'like me to?": sms_id="forgot_customer_number_website". '
        "No mobile: tell them only what your knowledge base says about "
        "finding it. Tried and still can't get it → hand the call off"
        ".",
        "templates": ["forgot_customer_number_website"],
    },
    "freeze_lost_stolen_card": {
        "disabled_instructions": 'No identity check first. After "Oh no" '
        'or "I am sorry to hear that", ask "Have '
        "you noticed any payments you do not "
        'recognize?" If yes, or a charge they '
        "did not make, offer urgent help"
        ". Otherwise, "
        "if your knowledge base says how to freeze a card "
        "yourself, give that and ask if they can do it now. If it "
        "doesn't, or they can't, offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with "
        "the sms_id now, before you reply, with no "
        "offer.\n"
        "No identity check first.\n"
        '1. After "Oh no." or "I\'m sorry to hear that.", '
        "ask: \"Have you noticed any payments you don't "
        'recognize?"\n'
        "2. Yes, or a charge they didn't make → hand the call off"
        ".\n"
        "3. No → if your knowledge base says how to freeze a card "
        "yourself, give that and ask if they can do it now. Yes → offer the text: "
        'sms_id="freeze_lost_stolen_card_app". No steps known, they can\'t, or '
        "it isn't working → hand the call off"
        ".",
        "templates": ["freeze_lost_stolen_card_app"],
    },
    "get_statement": {
        "disabled_instructions": "Explain the statement-download steps in this "
        "topic. If they cannot find one or need one sent, "
        "offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Offer the text: sms_id="get_statement". Can\'t find one, '
        "or needs one sent → hand the call off"
        ".",
        "templates": ["get_statement"],
    },
    "new_beneficiary": {
        "disabled_instructions": "Explain the payee-creation steps in this topic. "
        "If they cannot use the app or online, offer the "
        "team.",
        "instructions": "Already asked for a text → start_send_sms with the "
        "sms_id now, before you reply, with no offer.\n"
        'Offer the text: sms_id="add_payee". Can\'t use the app '
        "or online → hand the call off.",
        "templates": ["add_payee"],
    },
    "online_banking_problems": {
        "disabled_instructions": "Explain only the troubleshooting "
        "steps you have. If still locked out, offer "
        "the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with "
        "the sms_id now, before you reply, with no "
        "offer.\n"
        'Offer the text: sms_id="troubleshooting_login". '
        "Still locked out → hand the call off"
        ".",
        "templates": ["troubleshooting_login"],
    },
    "order_replacement_card": {
        "disabled_instructions": "Explain the replacement-card steps in "
        "this topic. If they cannot use the app, "
        "offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with "
        "the sms_id now, before you reply, with no offer.\n"
        'Offer the text: sms_id="replace_card". Can\'t use '
        "the app → hand the call off"
        ".",
        "templates": ["replace_card"],
    },
    "overdraft_general": {
        "disabled_instructions": "Answer from this topic. If they want to apply "
        "now or ask about eligibility or their limit, "
        "offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with the "
        "sms_id now, before you reply, with no offer.\n"
        'Offer "I can text you a link. Would you like me to?": '
        'sms_id="overdraft_general". Wants to apply now or talk '
        "it through → hand the call off"
        ".",
        "templates": ["overdraft_general"],
    },
    "payment_confirmation_text": {
        "disabled_instructions": "Read the known payment confirmation "
        "details over the phone. Never claim a "
        "text was sent or initiate a new "
        "payment.",
        "instructions": "start_send_sms with "
        'sms_id="payment_confirmation", even if they '
        "name another number; it decides where it can "
        "go.",
        "templates": ["payment_confirmation"],
    },
    "standing_order": {
        "disabled_instructions": "Explain the recurring-payment steps in this "
        "topic. If they cannot use the app or online, "
        "offer the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Offer the text: sms_id="recurring_payments". Can\'t use '
        "the app or online → hand the call off"
        ".",
        "templates": ["recurring_payments"],
    },
    "statements_not_received": {
        "disabled_instructions": "Explain how to check or change "
        "statement preferences from this topic. "
        "If statements are still missing, offer "
        "the team"
        ".",
        "instructions": "Already asked for a text → start_send_sms with "
        "the sms_id now, before you reply, with no "
        "offer.\n"
        "Wants the steps → offer the text: "
        'sms_id="change_statement". Still missing → '
        "hand the call off"
        ".",
        "templates": ["change_statement"],
    },
    "unblock_card": {
        "disabled_instructions": "Explain the card-unblocking steps in this topic. "
        "If they did not block it or cannot use the app, "
        "offer the team.",
        "instructions": "Already asked for a text → start_send_sms with the sms_id "
        "now, before you reply, with no offer.\n"
        'Offer the text: sms_id="unblock_card". They didn\'t block '
        "it, or can't use the app → hand the call off"
        ".",
        "templates": ["unblock_card"],
    },
}


def initialize(conv) -> None:
    options = available_templates(conv)
    # Literal declarations let ADK validate topic variable references.
    conv.state.topic_sms_activate_card = OFF_INSTRUCTIONS
    conv.state.topic_sms_app_general = OFF_INSTRUCTIONS
    conv.state.topic_sms_app_not_working = OFF_INSTRUCTIONS
    conv.state.topic_sms_cancel_direct_debit = OFF_INSTRUCTIONS
    conv.state.topic_sms_change_address = OFF_INSTRUCTIONS
    conv.state.topic_sms_change_email = OFF_INSTRUCTIONS
    conv.state.topic_sms_change_statement = OFF_INSTRUCTIONS
    conv.state.topic_sms_delete_payee = OFF_INSTRUCTIONS
    conv.state.topic_sms_forgot_customer_number = OFF_INSTRUCTIONS
    conv.state.topic_sms_freeze_lost_stolen_card = OFF_INSTRUCTIONS
    conv.state.topic_sms_get_statement = OFF_INSTRUCTIONS
    conv.state.topic_sms_new_beneficiary = OFF_INSTRUCTIONS
    conv.state.topic_sms_online_banking_problems = OFF_INSTRUCTIONS
    conv.state.topic_sms_order_replacement_card = OFF_INSTRUCTIONS
    conv.state.topic_sms_overdraft_general = OFF_INSTRUCTIONS
    conv.state.topic_sms_payment_confirmation_text = OFF_INSTRUCTIONS
    conv.state.topic_sms_standing_order = OFF_INSTRUCTIONS
    conv.state.topic_sms_statements_not_received = OFF_INSTRUCTIONS
    conv.state.topic_sms_unblock_card = OFF_INSTRUCTIONS
    for name, topic in TOPIC_INSTRUCTIONS.items():
        conv.state[f"topic_sms_{name}"] = (
            topic["instructions"]
            if all(ready(conv, template) for template in topic["templates"])
            else OFF_INSTRUCTIONS + " " + topic["disabled_instructions"] + " "
            "Transfer only if the caller asks for it or accepts an offer; never just because you can't send a text."
        )
    conv.state.sms_options = ", ".join(options) or "none"
    conv.state.sms_capability_instructions = (
        "You can send only these texts (sms_id): " + ", ".join(options) + ". "
        "Never offer a text or collect a texting number for anything else: say you can't send "
        "that one and help over the phone instead. Never claim a text was sent unless the send "
        "tool says it was."
        if options
        else OFF_INSTRUCTIONS
    )


def decline(conv) -> str:
    conv.state.sms = {}
    if conv.current_flow == "sms_flow":
        conv.exit_flow()
    return f'SMS_UNAVAILABLE. Say: "{UNAVAILABLE}" ' + (
        "Carry on over the phone with the steps or facts you have; if you don't have them, say "
        "so. Don't collect a texting number, offer a text, make up steps or claim a text was "
        "sent. Stay with the caller's task; transfer only if they ask."
    )


def send(conv, to_number: str, template: str) -> bool:
    if not ready(conv, template):
        return False
    try:
        response = conv.send_sms_template(to_number, template)
    except Exception as e:
        conv.log.warning(
            "SMS send failed",
            template=template,
            error_class=type(e).__name__,
            error=str(e),
        )
        return False
    return (
        isinstance(response, dict)
        and isinstance(response.get("sid"), str)
        and bool(response["sid"].strip())
        and not response.get("error_code")
        and response.get("status") not in ("failed", "undelivered", "canceled")
    )
