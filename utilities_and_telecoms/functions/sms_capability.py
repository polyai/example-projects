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
    "pay_bill": {
        "disabled_instructions": "Give the website from the facts you have. If they can't pay "
        "online, offer to take the payment now with start_make_payment.",
        "instructions": "Already asked for a text → start_send_sms with the sms_id now, before "
        'you reply, with no offer.\nOffer "I can text you a link. Would you like me to?": '
        'sms_id="pay_online". Wants to pay now by phone → start_make_payment.',
        "templates": ["pay_online"],
    },
    "payment_confirmation_text": {
        "disabled_instructions": "Read the known payment confirmation details over the phone. "
        "Never claim a text was sent or start a new payment.",
        "instructions": 'start_send_sms with sms_id="payment_confirmation", even if they name '
        "another number; it decides where it can go.",
        "templates": ["payment_confirmation"],
    },
}


def initialize(conv) -> None:
    options = available_templates(conv)
    # Literal declarations let ADK validate topic variable references.
    conv.state.topic_sms_pay_bill = OFF_INSTRUCTIONS
    conv.state.topic_sms_payment_confirmation_text = OFF_INSTRUCTIONS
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
